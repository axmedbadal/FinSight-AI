<div align="center">

<img src="docs/banner.svg" alt="FinSight AI — a council of 15 expert agents for crypto trading research" width="100%">

<br>

**An open-source quantitative research platform where a council of 15 expert agents debates every crypto signal.**

Built in Python · ML ensemble · signal integrity gate · paper trading · TimescaleDB · live dashboard

<br>

[![CI](https://github.com/axmedbadal/FinSight-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/axmedbadal/FinSight-AI/actions/workflows/ci.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-22d3ee.svg?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab.svg?style=flat-square&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-d7ff64.svg?style=flat-square)](https://docs.astral.sh/ruff/)
[![Docker ready](https://img.shields.io/badge/docker-ready-2496ed.svg?style=flat-square&logo=docker&logoColor=white)](docker-compose.yml)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg?style=flat-square)](CONTRIBUTING.md)

[![Stars](https://img.shields.io/github/stars/axmedbadal/FinSight-AI?style=for-the-badge&logo=github&color=22d3ee)](https://github.com/axmedbadal/FinSight-AI/stargazers)
[![Forks](https://img.shields.io/github/forks/axmedbadal/FinSight-AI?style=for-the-badge&logo=github&color=818cf8)](https://github.com/axmedbadal/FinSight-AI/forks)
[![Issues](https://img.shields.io/github/issues/axmedbadal/FinSight-AI?style=for-the-badge&logo=github&color=f59e0b)](https://github.com/axmedbadal/FinSight-AI/issues)
[![Last commit](https://img.shields.io/github/last-commit/axmedbadal/FinSight-AI?style=for-the-badge&logo=git&color=10b981)](https://github.com/axmedbadal/FinSight-AI/commits/main)

[Quick start](#-quick-start) · [How it works](#-how-it-works) · [Operating modes](#-operating-modes) · [Dashboard](#-dashboard) · [Configuration](#-configuration) · [Testing](#-testing) · [Contributing](#-contributing)

</div>

---

## ✨ Why FinSight AI?

Most trading bots are a single model and a hard-coded rule. FinSight AI is built like a small research desk: specialised agents form opinions independently, disagree, and only act when a weighted consensus survives a mandatory integrity gate.

<table>
  <tr>
    <td align="center" width="33%">
      <h3>🧠 Council of Experts</h3>
      <p>15 agents across Technical, Execution, ML and Sentiment committees vote through weighted hierarchical consensus.</p>
    </td>
    <td align="center" width="33%">
      <h3>🛡️ Signal Integrity Gate</h3>
      <p>Every signal must pass meta-labeling, regime permissions and calibrated confidence before execution.</p>
    </td>
    <td align="center" width="33%">
      <h3>📊 Explainable by default</h3>
      <p>SHAP attributions, agent-level signals, rejection reasons and audit trails for every decision.</p>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <h3>⚖️ Risk-first sizing</h3>
      <p>VaR/CVaR exposure limits, Kelly criterion sizing, ATR-scaled exits, trailing stops and circuit breakers.</p>
    </td>
    <td align="center" width="33%">
      <h3>📈 Paper trading</h3>
      <p>Simulated fills with fees and slippage — measure a strategy end to end without an exchange account.</p>
    </td>
    <td align="center" width="33%">
      <h3>🔁 Adaptive retraining</h3>
      <p>Performance-decay monitoring triggers retraining and automatically disables underperforming agents.</p>
    </td>
  </tr>
</table>

### At a glance

| 👥 Agents | 🧪 Tests | 🧩 Features | 🕹️ Modes | 🗄️ Storage | 💸 Real orders |
|:---:|:---:|:---:|:---:|:---:|:---:|
| **15** in 4 committees | **600+** automated | **70+** technical & sentiment | **6** CLI modes | TimescaleDB / SQLite | **Never** |

---

## 🔭 How it works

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
    E -. rejected .-> K["Forensics<br/>rejection reasons"]
```

<br>

<table>
  <tr>
    <th align="left">Committee</th>
    <th align="center">Weight</th>
    <th align="left">Agents</th>
  </tr>
  <tr>
    <td><b>Technical</b></td>
    <td align="center">1.0</td>
    <td><code>MomentumAgent</code> · <code>MeanReversionAgent</code> · <code>VolBreakoutAgent</code> · <code>ScalperAgent</code> · <code>PatternRecogAgent</code> · <code>SeasonalityAgent</code></td>
  </tr>
  <tr>
    <td><b>Execution</b></td>
    <td align="center">0.8</td>
    <td><code>SmartRouterAgent</code> · <code>MarketMakerAgent</code> · <code>TWAPAgent</code> · <code>VWAPAgent</code></td>
  </tr>
  <tr>
    <td><b>ML</b></td>
    <td align="center">0.9</td>
    <td><code>PairsTradingAgent</code> · <code>DLAnalysisAgent</code> · <code>DRLAgent</code> · <code>AdaptiveGAAgent</code></td>
  </tr>
  <tr>
    <td><b>Sentiment</b></td>
    <td align="center">0.6</td>
    <td><code>SentimentAgent</code></td>
  </tr>
</table>

> Under the hood: LSTM, GRU, BiLSTM and attention models stacked with XGBoost and TabNet, conformal calibration of the final confidence, and multi-provider sentiment with failover.

---

## 🚀 Quick start

### 1 · Install

```bash
git clone https://github.com/axmedbadal/FinSight-AI.git
cd FinSight-AI

python -m venv .venv
# Windows:        .venv\Scripts\activate
# macOS / Linux:  source .venv/bin/activate

pip install -r requirements.txt -r requirements-dev.txt
```

### 2 · Configure

`config.json` is the single source of truth: 7 USDT pairs, five timeframes (`5m`–`1d`), risk limits, agent weights and per-pair strategy boosts.

Storage defaults to SQLite (`data/monitoring.db`). To use TimescaleDB or PostgreSQL, set a connection string or structured `DB_*` variables in a `.env` file — it is git-ignored, so never commit credentials. Preferred production form (credentials are percent-encoded by `db_layer.py`, never interpolated into a raw URL):

```bash
DB_HOST=localhost
DB_PORT=5432
DB_USER=app
DB_PASSWORD='your strong password with @ : / # % characters'
DB_NAME=finsight
DB_REQUIRE_DATABASE=1
```

A full percent-encoded `DATABASE_URL=postgresql://...` is also supported and selects TimescaleDB when set without `DB_BACKEND`. Or bring up TimescaleDB and the app together with Docker:

```bash
DB_PASSWORD='your strong password' docker compose up -d --build
```

### 3 · Run

```bash
# monitor the configured universe
python main.py --mode monitor

# or an explicit list of pairs
python main.py monitor --symbols SOLUSDT,XRPUSDT,SUIUSDT,DOTUSDT,ADAUSDT,XLMUSDT
```

### 4 · Open the dashboard

```bash
python monitoring_system/monitoring_api.py
# dashboard:  http://localhost:5000/dashboard
# landing:    http://localhost:5000/
```

---

## 🕹️ Operating modes

| Mode | Command | Purpose |
|:--|:--|:--|
| **collect** | `python main.py collect` | Fetch market data for the configured universe |
| **analyze** | `python main.py analyze` | Single-symbol analysis and signal generation |
| **monitor** | `python main.py monitor` | Real-time signal and paper-trade loop |
| **trade** | `python main.py trade --test --dry-run` | Trade mode (test / dry-run only) |
| **backtest** | `python main.py backtest` | Strategy backtests over historical data |
| **train** | `python main.py train --model-type lstm` | Train ML models (`lstm`, `gru`, `bilstm`, `attention`) |

---

## 🖥️ Dashboard

<div align="center">
  <img src="docs/dashboard-preview.svg" alt="Illustration of the FinSight AI dashboard layout" width="100%">
  <sub>Illustrative layout — run the app locally for the live dashboard.</sub>
</div>

<br>

A single-page Flask app with live updates over Socket.IO. Views: **Live**, **Trading**, **Forensics**, **Backtest**, **Intelligence**, **Agents**, **Validation**, **Reports** and **Settings**.

The dashboard, charts and fonts are served locally from `monitoring_system/static/`, so no CDN access is needed.

---

## ⚙️ Configuration

A few values can be overridden by environment variables:

| Variable | Purpose | Default |
|:--|:--|:--|
| `DATABASE_URL` | PostgreSQL / TimescaleDB connection string (selects TimescaleDB when set) | empty |
| `DB_BACKEND` | `sqlite` or `timescaledb` | `sqlite` from `config.json` |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_SSLMODE` | Structured PostgreSQL configuration; credentials are URL-encoded | unset |
| `DB_REQUIRE_DATABASE` | `1` disables SQLite fallback when PostgreSQL is selected | `0` |
| `DB_ALLOW_SQLITE_FALLBACK` | Local-dev-only opt-in fallback; ignored when `DB_REQUIRE_DATABASE=1` | `0` |
| `FINSIGHT_SECRET_KEY` | Flask session-signing key | random per process start |
| `NEWSAPI_KEY` | NewsAPI.org key for the news provider | none (provider disabled) |
| `LOG_LEVEL` | Logging verbosity of the `finsight_ai` package | `INFO` |

Database settings can also be placed in a `.env` file — see [`.env.example`](.env.example). Real environment variables always take precedence. `GET /healthz` is a liveness probe; `GET /readyz` checks the configured database (`200` ready, `503` not ready with a sanitized reason) and is the probe used by the Docker `HEALTHCHECK`.

<details>
<summary><b>Never commit secrets</b></summary>

<br>

`.env` is git-ignored and has never been tracked. If you deploy the dashboard on a network, set `FINAPI_TOKEN` and `FINSIGHT_SECRET_KEY`, and put it behind a TLS reverse proxy. See [SECURITY.md](SECURITY.md).

</details>

---

## 🧪 Testing

```bash
make test          # full suite (same exclusions as CI)
make test-fast     # unit + integration only
make test-smoke    # dashboard API + startup smoke tests
ruff check .       # lint
```

The full suite excludes `tests/test_*_smoke.py`, which spawn complete CLI subprocesses and use live data feeds; run them separately with `make test-smoke`.

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs lint, an
incremental strict mypy gate, a compile check, the test suite against a
TimescaleDB service container, the API smoke tests, dependency auditing,
Bandit/secret scanning and a Docker build plus compose runtime `/healthz` smoke check on every push and pull request.

---

## 🗂️ Project layout

```text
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
├── scripts/                      # dependency audit, import smoke, benchmarks
├── tests/                        # pytest suite
└── docs/                         # banner and artwork
```

---

## 📚 Documentation

| Document | What it covers |
|:--|:--|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Data flow, layers, council and gate design |
| [`INSTALLATION.md`](INSTALLATION.md) | Setup, dependencies, Docker, verification |
| [`CONFIGURATION.md`](CONFIGURATION.md) | Environment variables and every `config.json` section |
| [`DATABASE.md`](DATABASE.md) | SQLite / TimescaleDB, migration, backups, retention |
| [`BACKTESTING.md`](BACKTESTING.md) | Strategies, cost model, metrics, bias checklist |
| [`RISK_MANAGEMENT.md`](RISK_MANAGEMENT.md) | Sizing, VaR/CVaR, stops, circuit breakers |
| [`MODEL_TRAINING.md`](MODEL_TRAINING.md) | Model architectures, walk-forward, leakage |
| [`API.md`](API.md) | Dashboard REST and Socket.IO reference |
| [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) | Common failures and fixes |
| [`ROADMAP.md`](ROADMAP.md) | Verified work and current priorities |
| [`CHANGELOG.md`](CHANGELOG.md) / [`RELEASE_NOTES.md`](RELEASE_NOTES.md) | Changes and release history |
| [`FINSIGHT_AI_LIVING_DOC.md`](FINSIGHT_AI_LIVING_DOC.md) | Historical architecture overview |
| [`SYSTEM_REPORT.md`](SYSTEM_REPORT.md) | v1.2.0 system status report |
| [`V1_2_0_ENGINEERING_AUDIT.md`](V1_2_0_ENGINEERING_AUDIT.md) | PR #20 52-package audit, phases, commits and readiness |
| [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md) | v1.2.0 security audit and dependency findings |
| [`TEST_VERIFICATION_REPORT.md`](TEST_VERIFICATION_REPORT.md) | Final tests, static checks and verification limits |
| [`UPDATED_REMAINING_ISSUES.md`](UPDATED_REMAINING_ISSUES.md) | Open release gates and outstanding risks |
| [`FINAL_VERIFICATION_REPORT.md`](FINAL_VERIFICATION_REPORT.md) | v1.2.0 verification evidence and limits |
| [`V1_2_0_RELEASE_NOTES.md`](V1_2_0_RELEASE_NOTES.md) | Draft v1.2.0 release notes (not released) |
| [`AUDIT_HANDOFF.md`](AUDIT_HANDOFF.md) | Audit log of fixes and remaining backlog |
| [`SECURITY.md`](SECURITY.md) | Reporting vulnerabilities privately |
| [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) | Community standards |
| [`FinSight_AI_Complete_User_Guide.pdf`](FinSight_AI_Complete_User_Guide.pdf) | End-to-end user guide |
| [`FinSight_AI_Quick_Reference.pdf`](FinSight_AI_Quick_Reference.pdf) | Command and configuration cheat sheet |

### Release status

**Latest published release: `v1.1.0`** — see the
[release notes](https://github.com/axmedbadal/FinSight-AI/releases/tag/v1.1.0).
The v1.1.0 tag and prior `v1.0.0` release remain the stable published
baselines.

The **v1.2.0 engineering changes** are on pushed branches: `v1.2.0-engineering`
(7 code commits `ec6c4a1` through `87a7829`, plus the documentation commit) and
`v1.2.0-deps-ci-hardening` (hardening commits `40df9f2`, `19e7570`, `b20d209`,
docs commits `1552a7d`, `4ed2c76`; PR head `4ed2c76`). **Draft PR #21** is open against `main` for
review, but the changes remain **unreviewed, unmerged and unreleased**. `main`
and `origin/main` remain at `3858115`; no merge, tag or release exists for
v1.2.0. Remote CI run `52031925650` on `b20d209` completed **success** across
all 11 jobs (lint, typecheck, compile, SAST, security/smoke-api/test on Python
3.10 and 3.11.15, and Docker build/start/`/healthz`/PostgreSQL backend
assertion/teardown). Docs-only head `4ed2c76` also completed **success** in
run `52153083074` (all 11 jobs green). The release verdict is still **NOT READY FOR RELEASE**
because the blockers below remain open. PR #20 dependency review, verification
evidence and open items are recorded in
[`V1_2_0_ENGINEERING_AUDIT.md`](V1_2_0_ENGINEERING_AUDIT.md),
[`V1_2_0_RELEASE_BLOCKER_REPORT.md`](V1_2_0_RELEASE_BLOCKER_REPORT.md),
[`SECURITY_REMEDIATION_REPORT.md`](SECURITY_REMEDIATION_REPORT.md),
[`DOCKER_TIMESCALEDB_VERIFICATION.md`](DOCKER_TIMESCALEDB_VERIFICATION.md),
[`TEST_VERIFICATION_REPORT.md`](TEST_VERIFICATION_REPORT.md) and
[`UPDATED_REMAINING_ISSUES.md`](UPDATED_REMAINING_ISSUES.md).

---

## Implementation status (v1.2.0 engineering branch)

The v1.2.0 work wires the **design** into the default live signal path: signals
now route through the 15-agent `CouncilOrchestrator` and mandatory
`SignalIntegrityGate`, with a stale/gapped-candle gate before signal generation
and fail-closed `HOLD` behaviour when the council or a calibrated meta-labeler
is unavailable. The legacy 6-agent path is available only through the explicit
`council_v2_enabled=false` opt-out.

Other v1.2.0 work includes Binance WebSocket startup with REST fallback and
fail-safe feed health, enforced concentration/correlation risk limits and an
optional circuit-breaker gate, Gaussian-NLL training for uncertainty heads with
chronological out-of-sample validation, CVaR/buy-and-hold/execution-assumption
backtest reporting, batched monitoring writes, authenticated Socket.IO with
HTTP rate limiting, dashboard missing-data placeholders, and an incremental
strict mypy gate.

**Important limits:** paper trading only; no real orders; no profitability
claim. Untrained or uncalibrated ML predictions are not trustworthy and the
integrity gate rejects them until a trained, calibrated meta-labeler is
available. v1.2.0 has not been run against live network feeds or a
production-trained/calibrated model. Local Docker was unavailable; remote CI
run `52031925650` exercised compose build/start/`/healthz`/PostgreSQL backend
assertion/teardown, but real TimescaleDB extension/hypertable behavior,
built-image audit, Dockerfile `HEALTHCHECK` execution, and fixes to the
unsafe SQLite migration scripts remain open. Local database verification used
plain PostgreSQL 12.2, not TimescaleDB. Docker runtime, remote CI, live-feed
validation and residual dependency advisories are detailed in
[`V1_2_0_RELEASE_BLOCKER_REPORT.md`](V1_2_0_RELEASE_BLOCKER_REPORT.md),
[`DOCKER_TIMESCALEDB_VERIFICATION.md`](DOCKER_TIMESCALEDB_VERIFICATION.md),
[`SECURITY_REMEDIATION_REPORT.md`](SECURITY_REMEDIATION_REPORT.md) and
[`UPDATED_REMAINING_ISSUES.md`](UPDATED_REMAINING_ISSUES.md).

---

## 🤝 Contributing

Contributions of every size are welcome.

- 🐛 **Found a bug?** Open a [bug report](https://github.com/axmedbadal/FinSight-AI/issues/new?template=bug_report.yml).
- 💡 **Have an idea?** Open a [feature request](https://github.com/axmedbadal/FinSight-AI/issues/new?template=feature_request.yml).
- 🔧 **Sending code?** Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup and the checks to run before a pull request.
- 🔒 **Security issue?** Please report it privately as described in [SECURITY.md](SECURITY.md) — not as a public issue.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

---

## 📄 License

## Contact

Questions, feedback or ideas? Open an [issue](https://github.com/axmedbadal/FinSight-AI/issues) or email the maintainer at **[hollaholla466@gmail.com](mailto:hollaholla466@gmail.com)**. For security reports, please use the private advisory link in [SECURITY.md](SECURITY.md) instead of email or a public issue.

Released under the [MIT License](LICENSE).

## ⚠️ Disclaimer

FinSight AI is a research and educational project. It does **not** place real orders: signals are executed by a paper-trading engine with simulated fills. Nothing in this repository is financial advice, and past simulated performance does not indicate future results.

<div align="center">

<br>

**If FinSight AI is useful to you, consider giving it a ⭐ — it helps others find the project.**

<sub>Built with Python, Flask, Socket.IO, TimescaleDB and a healthy amount of scepticism about single-model trading bots.</sub>

</div>
