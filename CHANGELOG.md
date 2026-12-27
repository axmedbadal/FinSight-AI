# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project aims to
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased] - v1.2.0 engineering (not released)

Draft engineering changes initially on branch `v1.2.0-engineering` (base
`3858115`), committed in 7 code commits: `ec6c4a1`, `7bee834`, `a1d45a7`,
`35469a0`, `e1ccfa9`, `d468d1c`, `87a7829` (pushed at `99db06b`), followed by
hardening commits on `v1.2.0-deps-ci-hardening` (`40df9f2`, `19e7570`,
`b20d209`, plus documentation updates). Open as draft PR #21 against `main`;
not merged, tagged or released. Latest published release remains `1.1.0`.

### Added

- Hard pre-signal candle integrity gate (freshness, future timestamps,
  duplicates, ordering, gaps) and removal of stale feature-CSV fallback
  (DATA-3 / SIG-1).
- Binance WebSocket lifecycle wiring with rolling live CSVs, REST fallback and
  fail-safe feed health transitions (`DEGRADED` until a live WS event,
  `STALE` on REST failure) (DATA-1 / DATA-2).
- Pre-trade sector, geographic, asset-class and correlation exposure limits;
  optional fail-closed circuit breaker; `main.py` no longer fabricates a mock
  risk approval (RISK-1 / RISK-2).
- Gaussian-NLL uncertainty-head training, chronological out-of-sample guards,
  calibration metrics (Brier/ECE) and chronological heterogeneous-ensemble
  meta/calibration split (ML-1).
- Backtest CVaR 95/99, buy-and-hold baseline, execution-assumption metadata and
  execution comparison API with comparability caveat (DOC-2).
- Authenticated Socket.IO connections/events, in-memory per-client HTTP rate
  limiter with 429/`Retry-After`, Bandit high/high and detect-secrets CI jobs,
  incremental strict mypy CI job, and `scripts/check_secrets_scan.py`
  (SEC-1 / SEC-2 / SEC-3 / QA-1).
- Minimal unauthenticated `GET /healthz` liveness endpoint for Docker/CI
  health checks; `Dockerfile` and `DEPLOYMENT.md` updated.
- Batched monitoring metric writes using grouped `executemany` with per-item
  fallback (PERF-1).
- Dashboard explicit missing-data placeholders, non-finite equity filtering and
  auth-aware token bootstrapping for REST/Socket.IO (UI-1 / UI-2).
- Tests for live council integration, candle/data feed resilience, risk gate,
  ML uncertainty, backtest integrity, monitoring batch writes, security
  hardening, `/healthz`, and marker-aware requirements parsing.
- Python-version markers so Python 3.10 keeps compatible pandas 2.x/NumPy
  `<2.4` ranges while Python 3.11+ selects reviewed pandas 3.1.2/NumPy 2.4.6
  ranges after auditing Dependabot PR #20 (PR not merged).
- CI `docker` job now starts the compose stack and polls `/healthz` before
  teardown; adopted `actions/upload-artifact@v7` from PR #19.

### Changed

- Default live signal path now uses the 15-agent `CouncilOrchestrator` plus
  mandatory `SignalIntegrityGate`, failing closed to `HOLD`/confidence 0 when
  the council or a trained/calibrated meta-labeler is unavailable; legacy
  6-agent path requires explicit `council_v2_enabled=false` (ARCH-1).
- Paper closes on stop-loss/take-profit/max-hold now persist net realized PnL
  and documented `pnl_percent`; timezone normalization fixed for meta-labeler
  datetime conversion (QA-2 / QA-3).
- README, API, backtesting, deployment and verification/audit reports updated
  with explicit implemented/verified vs unverified status.

### Fixed

- `SignalIntegrityGate.validate` missing-attribute path now constructs a valid
  `CheckResult` (`null_attribute`) instead of raising `TypeError`.
- Docker healthcheck no longer calls the now-authenticated
  `/api/monitoring/components/status` without credentials (would report
  unhealthy after SEC-1).
- Five high-severity Bandit findings fixed (non-cryptographic MD5 marked
  `usedforsecurity=False`; Jinja2 environment uses `autoescape=True`).

### Verification (local, Python 3.10.7)

> **Superseding verification note (updated 2026-12-27):** Later hardening
> updated the SoupSieve marker to fail closed on Python 3.11.0-3.11.4, moved
> the Docker base to `python:3.11.15-slim`, expanded `smoke-api` to 3.10 +
> 3.11.15, added a CI Docker PostgreSQL backend assertion, and re-ran clean
> venvs Python 3.10.20 and 3.11.15 against temp plain PostgreSQL 12.2: full
> suite **868 passed, 1 skipped** on both; requirements tests **25 passed** on
> both; smoke-api 33 passed/2 skipped on both; targeted security/auth 20
> passed. Audits: 3.11.15 exit 0 with **2 blocked no-fix advisories**
> (`pillow` CVE-2026-137940, `lightgbm` CVE-2026-92786), not 0; 3.10.20 exit 0
> with 96 blocked. Hardening commits `40df9f2`, `19e7570`, `b20d209` were
> pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against
> `main`. Remote CI run `52031925650` on `b20d209` completed **success**
> (2026-12-27T00:45:12Z) across all 11 jobs: lint, typecheck, compile, SAST,
> security/smoke-api/test on 3.10 and 3.11.15, and Docker (build, compose
> up/healthy, `/healthz` response, `PostgreSQL backend verified`, and
> `docker compose down -v` teardown). Docs-only head `4ed2c76` also completed
> **success** in run `52153083074` (all 11 jobs green; PR #21 remains draft). Still **NOT RUN / NOT EXPLICITLY
> VERIFIED:** real TimescaleDB extension/hypertable behavior on the CI
> TimescaleDB image, Dockerfile `HEALTHCHECK` execution, built-image
> `pip-audit`, and live feeds/production ML calibration. Migration scripts
> failed validation (they skip/do not insert source rows yet exit 0). Release
> verdict remains **NOT READY FOR RELEASE**; see
> `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`,
> `DOCKER_TIMESCALEDB_VERIFICATION.md` and `UPDATED_REMAINING_ISSUES.md`.

- Full pytest suite (3 CLI smoke files excluded): **870 passed, 8 warnings in
  382.43 s (0:06:22)**; baseline on `3858115`: 759 passed, 4 skipped.
- `ruff check .`: all checks passed; `py_compile main.py` and `compileall` exit
  0; `scripts/import_smoke.py`: 20 core modules imported.
- Incremental strict mypy: success on 3 gated modules.
- Bandit high/high: exit 0, 0 high findings; secret scan clean (0 findings).
- Dependency audit after marker edits: exit 0, 277 resolved dependencies, 0
  actionable advisories, 93 Python-3.10-blocked advisories (filelock 44,
  pillow 42, soupsieve 3, tornado 4).

### Not verified / open

- Remote GitHub Actions CI on these commits; local Docker runtime and
  PostgreSQL/TimescaleDB E2E; Python 3.11 install/import/audit; live exchange
  feeds; production-trained/calibrated ML model and real-data validation;
  controlled PERF-1 benchmark. See `UPDATED_REMAINING_ISSUES.md` and
  `TEST_VERIFICATION_REPORT.md`. Paper trading only; no profitability claim.

## [1.1.0] — 2026-12-13

Correctness and runtime-stability release. No real-money execution was added;
paper trading remains the only execution mode. No API routes were removed.

### Fixed — paper trading and accounting

- Closing trades now persist the **net realized PnL** instead of only
  `-exit_commission`, so `SUM(realized_pnl)`, equity history and the dashboard
  agree.
- `pnl_percent` is computed from net realized PnL over entry notional.
- `get_available_cash` and the minimum-hold guard reuse the active transaction
  cursor instead of opening and closing a shared cached connection, which used
  to break inserts (`database is locked`).
- Equity snapshots subtract open-position notional from cash.
- `OrderExecutor` reports an engine `False` as `REJECTED` (not filled) and
  passes the raw price so slippage is not applied twice.

### Fixed — risk

- `RiskManager.check_risk` fails closed on non-numeric/non-finite/non-positive
  portfolio values, corrupt position sizes, and unusable final sizes. Every
  rejection is logged with a reason.

### Fixed — backtesting

- Correct short equity and PnL accounting.
- Entry transaction cost is included in closed-trade PnL.
- Open positions are liquidated at the end of the test and recorded.
- Win rate uses closed trades only; Sortino is annualised once; annualised
  return handles wiped-out equity.
- Added `expectancy`, `average_win`, `average_loss`, `trade_count`, `exposure`
  and `average_holding_seconds` metrics.

### Fixed — signals

- Council agent exceptions are logged and attributed as `agent_error` instead of
  being silently reported as `no_signal`.

### Fixed — monitoring, dashboard and database

- `SignalMonitor` normalises ISO-string and datetime timestamps (no more
  repeating `'>' not supported between str and datetime`).
- Portfolio-risk query is schema-aware (`realized_pnl` or `pnl`) instead of
  failing with `no such column: pnl`.
- Shared SQLite connections are opened with `check_same_thread=False`; the
  writer queue no longer closes cached connections.
- `alerts` schema is complete and older databases are migrated idempotently;
  `model_performance` and `risk_metrics` tables added.
- `/admin/*` is covered by the bearer-token guard.
- Monitoring schema DDL is committed before the SQLite-only legacy `alerts`
  `PRAGMA` migration (now on its own connection). Previously, on
  PostgreSQL/TimescaleDB the `PRAGMA` aborted the DDL transaction and the
  subsequent commit silently rolled back every monitoring table.

### Fixed — execution and risk integrity (2026-12-14)

- `TradingOrchestrator` now fails closed when the risk gate raises or returns a
  malformed decision; previously execution could continue.
- `OrderExecutor` runs a second risk pass with the actual order quantity and
  price, so per-asset and exposure limits are checked against the real notional.
- The duplicate-position guard no longer blocks an opposite-side reduce/close
  order; `Position.side` records the held direction.
- The in-memory risk book is reconciled from the durable paper ledger after
  every fill, so closed positions stop consuming exposure.
- Realized PnL now updates daily loss, weekly loss and drawdown state, with
  period rollover and a high-water mark.
- `tf_directions` is plumbed from `TradingOrchestrator` to the council and
  integrity gate.
- A meta-labeler exception is logged and treated as a missing prediction instead
  of crashing the council.
- `PaperTradingEngine.get_equity()` provides read-only equity using the same
  calculation as snapshots.

### Fixed — backtest integrity

- Backtests now fill on the **next bar's open** by default
  (`execution_delay_bars=1`), removing same-bar close look-ahead. Legacy
  same-bar output requires an explicit `execution_delay_bars=0`.
- Entry/exit/stop/take-profit prices use the execution bar; costs are charged on
  both legs. Drawdown and equity math are hand-checked by deterministic tests.

### Fixed — data, feed and database

- `DataCollector.validate_data` removes duplicate OHLCV timestamps keeping the
  latest revision, preventing replay/overlap bars from double-counting volume.
- `BinanceWSStreamer` backs off after clean server closes as well as transport
  errors, preventing a reconnect hot loop.
- Interrupted paper-ledger writes roll back and retry exactly once; a restart
  sees a clean ledger.

### Added

- Required end-to-end test `tests/integration/test_complete_trading_pipeline.py`
  (12 cases: success, invalid signal, stale data, missing predictions,
  insufficient capital, excessive exposure, duplicate signal, engine rejection,
  DB failure, close/reduce, restart recovery, MTF plumbing).
- `tests/unit/test_risk_gate.py` (32), `test_trading_orchestrator.py` (10),
  `test_backtest_integrity.py` (8), `test_data_feed_resilience.py` (11),
  `test_db_recovery.py` (7), `tests/browser/test_dashboard_browser.py` (4).
- Regression tests for council isolation, risk fail-closed, paper accounting and
  backtest metrics, monitoring runtime fixes, `alerts` migration, order
  executor rejection, and checksum-verified backup/restore.
- `DEPLOYMENT.md` and `reports/01`–`reports/20`.
- Genuine dashboard screenshots in `docs/screenshots/` (10 captures).
- v1.1.0 integrity reports: `V1_1_0_ENGINEERING_REPORT.md`,
  `BACKTEST_INTEGRITY_REPORT.md`, `TRADING_PIPELINE_VERIFICATION.md`,
  `RISK_MANAGEMENT_AUDIT_V1_1.md`, `SECURITY_REVIEW_V1_1.md`,
  `PERFORMANCE_COMPARISON_V1_1.md`, `V1_1_0_RELEASE_NOTES.md`.

### Verification

- Full suite: **760 passed, 59 warnings in 99.79 s** on Python 3.10.7 / Windows
  10, with the three subprocess CLI smoke files excluded.
- `ruff check .` — all checks passed; `compileall` exit 0; import smoke OK.
- Dependency audit — exit 0; 0 actionable, 93 advisories blocked by Python 3.10
  (filelock 44, pillow 42, orjson 4 with no patch, soupsieve 3).
- Browser — 4 Playwright/Chromium tests passed; 9 tabs, keyboard navigation,
  Socket.IO "Live", zero JS/console errors.
- Benchmarks (same host, baseline `0463a8f`): feature −36.8%, backtest −35.8%,
  council −24.3%, risk check −50%; API health +15.5% (noisy 20-sample). See
  `reports/benchmark_v1_1_0.json`.

### Changed

- Documentation now states the live path's 6-expert council, unwired WebSocket
  streamer, unauthenticated Socket.IO and untrained uncertainty heads as open
  items rather than implying they are complete.

## [1.0.0] — 2026-12-11

### Security

- Raised runtime security floors: `torch>=2.13.0`, `transformers>=5.10.0`,
  `Flask>=3.1.3`, `Flask-CORS>=6.0.0`, `requests>=2.33.0`,
  `python-dotenv>=1.2.2`, `scikit-learn>=1.5.0`, `lightgbm>=4.6.0`,
  `pydantic>=2.4.0`.
- Removed the API authentication bypass caused by substring-matching
  `localhost` in `Origin`/`Referer`. The origin host is now compared exactly
  and only for loopback.
- Stopped logging a prefix of the generated API token.
- Added a dependency audit gate (`scripts/audit_dependencies.py`) that fails
  only on installable fixes and reports Python-version-blocked advisories.
- Documented unfixable-on-3.10 transitive advisories (Pillow, soupsieve,
  filelock, tornado) and the torch/orjson advisories with no patch.
- Enabled private vulnerability reporting (repository settings).

### Changed

- Consolidated dependencies into the root `requirements.txt` and
  `requirements-dev.txt`. Nested requirement files are now `-r` shims to stop
  Dependabot drift.
- Moved `jupyter`, `ipywidgets` and `pytest-asyncio` to development
  requirements.
- Added `psycopg2-binary` so the synchronous dashboard path and migration
  scripts can actually use PostgreSQL/TimescaleDB.
- `DatabaseManager` now falls back to SQLite when `DATABASE_URL` is empty
  instead of constructing an unusable TimescaleDB backend.
- Fixed `/api/monitoring/summary` returning 500 on PostgreSQL: the `metrics`
  schema now declares `timestamp` as `DATETIME` (translated to `TIMESTAMP`), and
  the summary query casts legacy TEXT columns and uses the correct boolean
  literal for `resolved`.
- Fixed measured-accuracy query using `SUM(boolean)` on PostgreSQL; it now sums
  `CASE WHEN ... THEN 1 ELSE 0 END`.
- Added Python-version markers for transitive security floors that require
  Python ≥3.11.

### Performance

- `backtester` imports Matplotlib lazily, only when generating chart files.
- `main.py` imports `ml_trainer` lazily inside the orchestrator.
- `signal_generator` imports `ModelCalibrator` lazily.
- Measured `import main` improvement: **26.5 s → ~10 s** on the reference
  Windows machine.

### Added

- `scripts/audit_dependencies.py` — CI-safe dependency audit.
- `scripts/import_smoke.py` — core import verification.
- `scripts/benchmark.py` — reproducible micro-benchmarks.
- Tests: `test_requirements_parse.py`, `test_repository_hygiene.py`,
  `test_monitoring_auth.py`, `test_db_layer_config.py`,
  `test_monitoring_schema.py`.
- Docs: `ARCHITECTURE.md`, `INSTALLATION.md`, `CONFIGURATION.md`,
  `DATABASE.md`, `BACKTESTING.md`, `RISK_MANAGEMENT.md`, `MODEL_TRAINING.md`,
  `TROUBLESHOOTING.md`, `API.md`, `ROADMAP.md`.
- Reports: `OPEN_SOURCE_READINESS_REPORT.md`, `SYSTEM_VERIFICATION_REPORT.md`,
  `SECURITY_AUDIT_REPORT.md`, `PERFORMANCE_BENCHMARK_REPORT.md`,
  `ARCHITECTURE_AUDIT_REPORT.md`, `REMAINING_ISSUES.md`.

### CI

- Added top-level `permissions: contents: read` and concurrency cancellation.
- Added `compileall` for packages, `pip check`, and an import smoke test.
- Added a `security` job using the dependency audit gate, run on both Python
  3.10 (floor) and 3.11 (recommended) with per-version artifacts.
- Kept required check names (`lint`, `compile`, `test`, `smoke-api`) intact.

### Tests

- Full suite: **640 passed in 45.48 s** locally (Python 3.10.7, Windows 10)
  after the changes; see `SYSTEM_VERIFICATION_REPORT.md`.
- Reduced the heterogeneous-ensemble walk-forward test runtime by bounding
  epochs/hidden size while keeping the stacking path covered.

### Verification

- `ruff check .` → all checks passed.
- `scripts/import_smoke.py` → 20/20 core modules imported.
- `scripts/audit_dependencies.py` (Python 3.10) → exit 0; 97 non-actionable
  advisories (blocked by `Requires-Python` or no patch), 0 actionable.
- `scripts/audit_dependencies.py` (Python 3.11, CI) → exit 0; 4 non-actionable
  `orjson` advisories (no published fix), 0 actionable.
- `docker compose build` → passed in CI.
- Added a 1280×640 social preview card (`docs/social-preview.png`) and its
  generator (`scripts/make_social_preview.py`).

## [0.1.0] — prior history

Earlier development established the council, signal pipeline, paper trading,
dashboard, SQLite/TimescaleDB support and Docker configuration. See the git
history and `AUDIT_HANDOFF.md` for details.
