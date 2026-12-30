# v1.2.0 Release Blocker Report

**Date:** 2026-12-30
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`)
**Verification commits:** `3678c21c1469b8f8addb4d90f303501e55417d4e` (implementation), `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4` (packaging/secret-scan fix), `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3` (runtime image cleanup), `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` (runtime pip removal and builder dependency check)
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Draft PR:** #21 open, draft, unmerged
**Release verdict:** **NOT READY FOR RELEASE**

This report supersedes the 2026-12-29 reconciliation blocker snapshot. B1, B2,
B3, and B7 are now implemented and verified. B4, B5, and B6 have implemented
controls and regression tests, but retain residual risks or missing production
evidence. No trading strategy, signal, sizing, risk calculation, or model logic
was changed; paper-only and fail-closed behavior is preserved.

---

## 1. Workstream status summary

| ID | Workstream | Status | Verification evidence | Remaining limitation |
|:--|:--|:--|:--|:--|
| B1 | Dockerfile `HEALTHCHECK` and runtime health | **RESOLVED** | CI `docker` job verifies `/healthz` + `/readyz` 200, container `healthy`, DB outage produces `/readyz` 503 + `/healthz` 200 + container `unhealthy`, recovery returns to healthy. | Remote CI verification only; no local Docker engine. |
| B2 | DB readiness, backend selection, fail-closed persistence | **RESOLVED** | `check_database_readiness()` + `/readyz` sanitized 200/503; `/healthz` liveness unchanged; explicit backend selection; PostgreSQL outage raises `DatabaseUnavailableError` with no SQLite fallback/file creation; `PaperTradingEngine.execute_signal` re-raises persistence failure. 29 dedicated unit tests + CI outage/recovery steps. | Local SQLite default remains for explicit local development/tests. |
| B3 | Secure `DATABASE_URL` encoding and malformed URL handling | **RESOLVED** | Structured `DB_*` env builds percent-encoded DSN (`@ : / # %` and Unicode); malformed URLs rejected without echoing credentials; credentials redacted; CI `migration-integration` includes real connection test with encoded reserved-character password. | Production secret-manager wiring is deployment-specific and documented, not bundled. |
| B4 | Dependency audits and advisory handling | **PARTIALLY RESOLVED - OPEN RESIDUAL RISK** | Unused LightGBM removed; explicit Python-version floors/markers; pip-audit **0 actionable** on Python 3.10 and 3.11.15; built-image Python HIGH findings reduced 5 -> 1 -> 1 -> 0 via `cb5c3ff`/`cca8880`/`8bbe2b0`. | 90 unfixed Debian OS HIGH/CRITICAL findings; 1 no-fix `pillow` advisory on Python 3.11.15; Python 3.10 has 96 blocked advisories requiring Python >=3.11 or no fix. Maintainer acceptance not recorded. |
| B5 | Market-data connectivity, validation, fallback | **PARTIALLY RESOLVED - OPEN RESIDUAL RISK** | `ws_streamer.py` value/timestamp validation, stale/future/malformed `DEGRADED` handling; 23 contract tests + 14 WS tests; REST 429/retry and fallback tests; optional live probe **3 passed** (Binance REST, Binance WS, Yahoo chart) unauthenticated, no orders. | Single live probe is not production reliability/SLA/soak evidence; live test is optional and not in required CI gate. |
| B6 | ML validation framework and realistic backtests | **PARTIALLY RESOLVED - OPEN RESIDUAL RISK** | Standalone `ml_validation.py` + `scripts/run_ml_validation.py`; 25 tests; chronological/walk-forward leakage guards; Brier/ECE/precision/recall/regime metrics; cost-aware OOS backtests; fail-closed `HOLD` unless calibrated (`model_version > 0`), then `PAPER_SIGNAL` only; provenance and `profitability_claim: false`. | No curated tracked real historical dataset, no production calibration study, no profitability evidence; local untracked CSV OOS SMA run returned mean -5.49%. |
| B7 | Container hardening and pinned images | **RESOLVED** | Multi-stage digest-pinned `python:3.11.15-slim-bookworm`; non-root uid/gid `10001`; runtime libs limited to `ca-certificates libgomp1 libpq5`; no `gcc`; system packaging tools/ensurepip and runtime pip removed, builder `pip check` clean; TimescaleDB pinned `2.32.3-pg16` by digest; compose `cap_drop: ALL`, `no-new-privileges`, `init: true`, tmpfs `/tmp`; CI verifies non-root and no `gcc`. | Root filesystem writable by design because `/api/settings` atomically rewrites `/app/config.json`; documented exception. Remote CI Docker only. |

---

## 2. Blocker details and closure criteria

### B1 - Dockerfile healthcheck (RESOLVED)

- `Dockerfile` `HEALTHCHECK` calls `/readyz`, not `/healthz`, so a DB-dependent
  container reports unhealthy when persistence is unavailable.
- `docker-compose.yml` app healthcheck also calls `/readyz`.
- CI `docker` job verifies healthy start, `/readyz` 503 during DB outage,
  `/healthz` 200 liveness preserved, container `unhealthy` transition, and
  recovery to `/readyz` 200 and `healthy`.

### B2 - Database readiness and backend fail-closed behavior (RESOLVED)

- `config.json` default backend is explicit `sqlite` for local development.
- PostgreSQL/TimescaleDB selected explicitly via `DB_BACKEND=timescaledb`,
  structured `DB_*` env, or `DATABASE_URL`; missing required configuration
  fails closed with `DatabaseConfigurationError`.
- `DB_ALLOW_SQLITE_FALLBACK=1` is an explicit local escape hatch only and is
  ignored when `DB_REQUIRE_DATABASE=1`; compose sets `DB_REQUIRE_DATABASE=1`
  and `DB_ALLOW_SQLITE_FALLBACK=0`.
- PostgreSQL outage raises sanitized `DatabaseUnavailableError`; no SQLite
  file is created as fallback.
- `check_database_readiness()` returns sanitized status; `/readyz` responds 200
  ready or 503 not_ready with backend/reason only; `/healthz` remains liveness.
- `PaperTradingEngine.execute_signal` re-raises DB connection/cursor failures
  after sanitized logging so orchestrator reports `ERROR` and never records an
  order in the ledger when persistence is unavailable.
- Tests: `tests/unit/test_database_readiness_and_config.py` (29 tests) covers
  encoding, backend selection, failed connection/outage/no SQLite file,
  readiness/recovery, endpoint sanitization, and paper fail-closed behavior.

### B3 - Secure `DATABASE_URL` handling (RESOLVED)

- `build_database_url()` percent-encodes username/password reserved characters;
  tests cover `@`, `:`, `/`, `#`, `%`, and Unicode passwords, plus malformed
  URLs and invalid ports.
- `validate_database_url()` rejects malformed DSNs with sanitized
  `DatabaseConfigurationError`; `redact_database_url()` masks credentials.
- Structured `DB_HOST`/`DB_PORT`/`DB_USER`/`DB_PASSWORD`/`DB_NAME`/`DB_SSLMODE`
  is the recommended production configuration; `.env.example`, `README.md`,
  `DEPLOYMENT.md`, `CONFIGURATION.md`, and `DATABASE.md` document it without
  real secrets.
- CI `migration-integration` job runs
  `tests/integration/test_database_url_integration.py` against PostgreSQL with
  a reserved-character password, confirming real connection and `SELECT`.

### B4 - Dependency audits and residual advisories (PARTIAL / OPEN RISK)

Completed:

- Removed unused `lightgbm>=4.6.0` after repository search confirmed no tracked
  import/runtime usage; requirement tests assert removal and built-image check
  confirms lightgbm is absent.
- Added/maintained Python-version-specific security floors and markers
  (`pillow`, `soupsieve`, `filelock`, etc.) and verified both Python 3.10 and
  3.11.15 CI environments.
- CI dependency audit (pip-audit):
  - Python 3.10: 294 resolved dependencies, 96 advisories, **0 actionable**,
    96 blocked (filelock 44, pillow 43, tornado 4, soupsieve 3, transformers 1,
    bleach 1); blocked reasons: patched release requires Python >=3.11 (94) or
    no patched release published (2).
  - Python 3.11.15: 291 resolved dependencies, 1 advisory, **0 actionable**,
    1 blocked (`pillow 13.0.0`, CVE-2026-137940, no patched release published).
- Built-image Trivy audit (HIGH/CRITICAL):
  - Python packages: 5 HIGH at `3678c21` (`jaraco.context 5.3.0 -> 6.1.0`,
    `setuptools 70.3.0 -> 78.1.1`, `wheel 0.45.1 -> 0.46.2` across system/venv
    copies), 1 HIGH at `cb5c3ff` (`setuptools 70.3.0` system copy), 1 HIGH at
    `cca8880` (pip-vendored metadata reporting `setuptools 70.3.0`), **0 after
    `8bbe2b0`** (runtime `/opt/venv` pip removed; builder `pip check` clean).
  - Debian 12.15 OS: **90 unfixed findings** (88 HIGH, 2 CRITICAL: `libsqlite3-0`
    CVE-2025-7458 and `zlib1g` CVE-2023-45853); no fixed package version was
    available from Debian at scan time. CI fails on fixable HIGH/CRITICAL
    findings and uploads the full report artifact; unfixed findings are visible,
    not suppressed.

Still open:

- Maintainer must document risk acceptance for the 90 unfixed Debian OS
  findings and the Python no-fix/blocked advisories, and decide whether Python
  3.10 remains supported given fixes require Python >=3.11.
- Base image digest refresh and advisory monitoring cadence must be owned by
  maintainers.

### B5 - Market data reliability (PARTIAL / OPEN RISK)

Completed:

- `ws_streamer.py` validates numeric OHLCV, finite values, positive prices,
  non-negative volume, `high >= low`, valid timestamps; rejects stale klines
  (`age > interval * 2`) and far-future timestamps (`> 60 s`), reports
  `DEGRADED`, and does not emit invalid candles as valid data.
- Consecutive malformed messages trigger `DEGRADED malformed_messages`
  (threshold 3) and reset on a valid message; reconnect/status lifecycle
  preserved.
- `tests/unit/test_market_data_contract.py` (23 tests) covers parsing,
  malformed/stale/future rejection, subscriptions, reconnection, REST 429
  retry/backoff, Yahoo circuit breaker, REST fallback `DEGRADED`/`STALE`,
  signal gate rejecting stale/invalid data to `HOLD`, and invalid row dropping.
- `tests/unit/test_ws_streamer.py` (14 tests) updated for current-clock
  timestamps; 37 targeted tests passed.
- Optional unauthenticated public connectivity probe
  (`tests/integration/test_live_market_data_connectivity.py`) ran locally:
  **3 passed in 12.60 s** - Binance public REST klines, Binance public
  WebSocket kline subscription/parsing, and Yahoo public chart endpoint. No
  credentials, private API, or order execution used.

Still open:

- Single connectivity success is not production reliability evidence; no soak,
  prolonged disconnect, rate-limit pressure, latency, or SLA validation was
  performed.
- Probe depends on external network and remains optional (not a required CI
  gate); deterministic mocked contract tests are the CI gate.

### B6 - ML validation and backtesting (PARTIAL / OPEN RISK)

Completed:

- Standalone `ml_validation.py` (research-only, not wired into live trading)
  provides dataset quality checks, chronological and expanding walk-forward
  splits with leakage/order checks, Brier score, ECE, precision/recall/F1,
  per-regime metrics, and fail-closed decision policy (`HOLD` unless calibrated
  with `model_version > 0` and finite probability above threshold; even then
  only `PAPER_SIGNAL`).
- `evaluate_walk_forward_classifier`, `cost_aware_backtest`, and
  `evaluate_oos_backtest` include configurable commission, slippage, and
  execution delay; provenance marks synthetic fixtures vs local raw CSV; all
  outputs set `profitability_claim: false`.
- 25 tests in `tests/unit/test_ml_validation_framework.py` verify hand-calculated
  metrics, split ordering/overlap rejection, walk-forward, cost impact,
  dataset quality, synthetic flagging, and production meta-labeler uncalibrated
  `HOLD` behavior.
- Synthetic walk-forward run: n=264 OOS, accuracy 0.5076, precision 0.5038,
  recall 1.0000, F1 0.6701, Brier 0.2445, ECE 0.1546, calibrated `false`,
  policy `HOLD (uncalibrated_model)`.
- Supplementary untracked local CSV (1000 clean rows, 2025-11-06T22:00Z to
  2025-12-18T13:00Z) 4-fold SMA(5,20) cost-aware OOS returns -1.997%, -1.933%,
  -7.846%, -10.182% (mean -5.49%), `profitability_claim: false`.

Still open:

- No curated, tracked real historical dataset and no production model
  calibration/walk-forward validation study; synthetic mechanics do not prove
  predictive skill or profitability.

---

## 3. Verification and review process

- Executed workstreams sequentially with regression tests, targeted test
  suites, lint/type/compile checks, Bandit, detect-secrets, dependency audits,
  remote Docker/Compose and TimescaleDB integration jobs.
- Final remote CI run `52819847738` on `8bbe2b0` passed all 12/12 jobs,
  including both Python test/security matrices, migration-integration, and
  Docker/Trivy/non-root/outage/recovery checks.
- Working tree inspected; only intended files changed; `git diff --check` clean.
- No tests deleted; no security advisories suppressed; no credentials exposed;
  no force-push; `main` untouched; PR #21 remains draft and unmerged.
- Full details, exact job results, file list, and evidence table are in
  `FINAL_VERIFICATION_REPORT.md`. Container/TimescaleDB details are in
  `DOCKER_TIMESCALEDB_VERIFICATION.md`; security details are in
  `SECURITY_REMEDIATION_REPORT.md`.

---

## 4. Decision

**NOT READY FOR RELEASE.** B1, B2, B3, and B7 are resolved. B4, B5, and B6
require explicit maintainer risk acceptance and/or missing real-world
validation evidence before any v1.2.0 release decision. No merge, tag, release,
deployment, or live-trading enablement is authorized.
