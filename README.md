<div align="center">

<img src="docs/banner.svg" alt="FinSight AI" width="100%">

**A crypto trading research platform run by a council of 15 expert agents.**

Built in Python · ML ensemble · paper trading · TimescaleDB · real-time dashboard

[![CI](https://github.com/axmedbadal/FinSight-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/axmedbadal/FinSight-AI/actions/workflows/ci.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-22d3ee.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab.svg)](https://www.python.org/downloads/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-d7ff64.svg)](https://docs.astral.sh/ruff/)
[![Docker ready](https://img.shields.io/badge/docker-ready-2496ed.svg)](docker-compose.yml)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

[Quick start](#quick-start) · [How it works](#how-it-works) · [Operating modes](#operating-modes) · [Dashboard](#dashboard) · [Configuration](#configuration) · [Testing](#testing) · [Contributing](#contributing)

</div>

## What is FinSight AI?

FinSight AI is an open-source quantitative research platform for crypto markets. It collects market data and news, turns them into 70+ technical and sentiment features, and lets a **Council of Experts** — 15 specialised agents in four committees — vote on every signal.

Weak ideas are stopped by a mandatory **signal integrity gate** (meta-labeling, regime permissions and calibrated confidence), positions are sized and capped by the **risk manager** (VaR/CVaR limits, Kelly sizing, circuit breakers), and a **paper-trading engine** executes them so strategies can be measured without risking capital. Every result is persisted to TimescaleDB or SQLite and streamed to a web dashboard.

## Features

- **Council of Experts** — 15 agents across Technical, Execution, ML and Sentiment committees, combined through weighted hierarchical consensus with per-regime weight boosts.
- **ML ensemble** — LSTM, GRU, BiLSTM and attention models stacked with XGBoost and TabNet, plus conformal calibration of the final confidence.
- **Signal integrity gate** — every signal must pass meta-labeler confidence and regime-permission checks before it can reach execution.
- **Explainable signals** — SHAP attributions alongside each prediction.
- **Risk management** — VaR/CVaR exposure limits, Kelly criterion sizing, ATR-scaled exits, trailing stops and circuit breakers.
- **Paper trading** — simulated fills with fees and slippage, so a strategy can be measured end to end without an exchange account.
- **Adaptive retraining** — performance-decay monitoring triggers retraining, and underperforming agents are auto-disabled.
- **Sentiment and macro overlay** — multi-provider crypto sentiment with failover, fear and greed index, macro sentiment weighting.
- **Backtesting** — multi-strategy backtests with transaction costs, adaptive slippage caps and equity curves.
- **Production plumbing** — TimescaleDB hypertables with a SQLite fallback, Docker and docker-compose, lint/compile/test/smoke CI.

## How it works

```mermaid
flowchart LR
    A["Binance OHLCV<br/>Yahoo Finance<br/>news and sentiment"] --> B["Data collector"]
    B --> C["Feature engineering<br/>70+ indicators"]
    C --> D["Council of Experts<br/>15 agents, 4 committees"]
    D --> E["Signal integrity gate<br/>meta-labeler, regimes"]
    E --> F["Risk manager<br/>VaR, Kelly sizing"]
    F --> G["Paper trading engine<br/>fees, slippage"]
    G --> H[("TimescaleDB<br/>or SQLite")]
    H --> I["Flask API<br/>Socket.IO"]
    I --> J["Dashboard<br/>live, trading, agents"]
```

| Committee | Weight | Agents |
|---|---|---|
| Technical | 1.0 | `MomentumAgent` · `MeanReversionAgent` · `VolBreakoutAgent` · `ScalperAgent` · `PatternRecogAgent` · `SeasonalityAgent` |
| Execution | 0.8 | `SmartRouterAgent` · `MarketMakerAgent` · `TWAPAgent` · `VWAPAgent` |
| ML | 0.9 | `PairsTradingAgent` · `DLAnalysisAgent` · `DRLAgent` · `AdaptiveGAAgent` |
| Sentiment | 0.6 | `SentimentAgent` |

## Quick start

### 1. Install

```bash
git clone https://github.com/axmedbadal/FinSight-AI.git
cd FinSight-AI
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

### 2. Configure

`config.json` is the single source of truth: 7 USDT pairs, five timeframes (`5m`–`1d`), risk limits, agent weights and per-pair strategy boosts.

Storage defaults to SQLite (`data/monitoring.db`). To use TimescaleDB or PostgreSQL instead, put the connection string in a `.env` file — it is git-ignored, and never commit credentials:

```bash
DATABASE_URL=postgresql://postgres:your_password@localhost:5432/finsight
```

With Docker, TimescaleDB and the app come up together:

```bash
DB_PASSWORD=your_password docker compose up -d --build
```

### 3. Run

```bash
# monitor the configured universe
python main.py --mode monitor

# or an explicit list of pairs
python main.py monitor --symbols SOLUSDT,XRPUSDT,SUIUSDT,DOTUSDT,ADAUSDT,XLMUSDT
```

### 4. Open the dashboard

```bash
python monitoring_system/monitoring_api.py
# http://localhost:5000/dashboard    (landing page at http://localhost:5000/)
```

## Operating modes

| Mode | Command | Purpose |
|---|---|---|
| `collect` | `python main.py collect` | Fetch market data for the configured universe |
| `analyze` | `python main.py analyze` | Single-symbol analysis and signal generation |
| `monitor` | `python main.py monitor` | Real-time signal and paper-trade loop |
| `trade` | `python main.py trade --test --dry-run` | Trade mode (test / dry-run) |
| `backtest` | `python main.py backtest` | Strategy backtests over historical data |
| `train` | `python main.py train --model-type lstm` | Train ML models (`lstm`, `gru`, `bilstm`, `attention`) |

## Dashboard

A single-page Flask app with live updates over Socket.IO. Views: **Live**, **Trading**, **Forensics**, **Backtest**, **Intelligence**, **Agents**, **Validation**, **Reports** and **Settings**.

The dashboard, charts and fonts are served locally from `monitoring_system/static/`, so no CDN access is needed. The API listens on port `5000`.

## Configuration

`config.json` holds the application settings. A few values can be overridden by environment variables:

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL / TimescaleDB connection string | empty — SQLite is used |
| `DB_BACKEND` | `sqlite` or `timescaledb` | value from `config.json` |
| `FINSIGHT_SECRET_KEY` | Flask session-signing key | random per process start |
| `NEWSAPI_KEY` | NewsAPI.org key for the news provider | none (provider disabled) |
| `LOG_LEVEL` | Logging verbosity of the `finsight_ai` package | `INFO` |

`DATABASE_URL` and `DB_BACKEND` can also be placed in a `.env` file — see [`.env.example`](.env.example). Real environment variables always take precedence.

## Testing

```bash
make test          # full suite (same exclusions as CI)
make test-fast     # unit + integration only
make test-smoke    # dashboard API + startup smoke tests
ruff check .       # lint
```

The full suite excludes `tests/test_*_smoke.py`, which spawn complete CLI
subprocesses and use live data feeds; run them separately with `make test-smoke`.

CI (`.github/workflows/ci.yml`) runs lint, a compile check, the test suite against a TimescaleDB service container, the API smoke tests and a Docker build on every push and pull request.

## Project layout

```
FinSight-AI/
├── main.py                       # CLI entry point
├── config.json                   # settings: universe, timeframes, risk, agents
├── council_v2.py                 # 15-agent council and hierarchical consensus
├── signal_integrity_gate.py      # mandatory gate every signal must pass
├── meta_labeler.py               # meta-labeling of raw signals
├── ml_trainer.py                 # LSTM / GRU / BiLSTM / attention training
├── heterogeneous_ensemble.py     # stacked LSTM + XGBoost + TabNet ensemble
├── risk_manager.py               # VaR/CVaR limits and Kelly sizing
├── order_executor.py             # paper-trading execution
├── backtester.py                 # strategy backtests
├── adaptive_retraining.py        # performance-decay monitoring and retraining
├── db_layer.py                   # TimescaleDB with SQLite fallback
├── monitoring_system/            # Flask API, Socket.IO and dashboard
├── finsight_ai/                  # agent package and shared core
├── tests/                        # pytest suite
└── docs/banner.svg               # README artwork
```

## Documentation

- [`FINSIGHT_AI_LIVING_DOC.md`](FINSIGHT_AI_LIVING_DOC.md) — architecture and module overview
- [`SYSTEM_REPORT.md`](SYSTEM_REPORT.md) — system status report
- [`AUDIT_HANDOFF.md`](AUDIT_HANDOFF.md) — audit log of fixes and remaining backlog
- [`SECURITY.md`](SECURITY.md) — how to report vulnerabilities privately
- [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) — community standards
- [`FinSight_AI_Complete_User_Guide.pdf`](FinSight_AI_Complete_User_Guide.pdf) and [`FinSight_AI_Quick_Reference.pdf`](FinSight_AI_Quick_Reference.pdf) — user guides
- [`finsight_ai/README.md`](finsight_ai/README.md) — agent package notes
- [`tests/README.md`](tests/README.md) — test suite layout

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup and the checks to run before opening a PR. By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md); please report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

Released under the [MIT License](LICENSE).

## Disclaimer

FinSight AI is a research and educational project. It does not place real orders: signals are executed by a paper-trading engine with simulated fills. Nothing in this repository is financial advice, and past simulated performance does not indicate future results.
