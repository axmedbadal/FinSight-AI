# System Report - v1.2.0 Engineering Branch

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot. Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` completed **success** across all 11 jobs including Docker compose smoke. Release verdict remains **NOT READY FOR RELEASE**; see `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering`
**Base / `main`:** `3858115` (`main` remains untouched)
**Published release:** `v1.1.0` (latest tag)
**Status:** Committed engineering work on `v1.2.0-engineering`, not pushed, not
reviewed via PR, not merged, not tagged and not released. No remote CI run
exists for these commits.

Code commits on this branch (oldest first):

| Commit | Summary |
|:--|:--|
| `ec6c4a1` | `chore(deps): gate pandas and numpy upgrades by Python version` |
| `7bee834` | `feat(runtime): wire 15-agent council gate and resilient market data` |
| `a1d45a7` | `feat(risk): enforce portfolio limits and fix paper close accounting` |
| `35469a0` | `feat(ml): train uncertainty heads and enforce chronological calibration` |
| `e1ccfa9` | `feat(backtest): add CVaR, baseline and execution-assumption reporting` |
| `d468d1c` | `feat(monitoring): batch metric writes and surface missing dashboard data` |
| `87a7829` | `feat(security): harden dashboard auth and expand CI quality gates` |

The required reports and documentation synchronization are in the final
documentation commit that follows these code commits.

---

## 1. Purpose and scope

This pass completes the v1.2.0 engineering work tracked from v1.1.0, plus an
audit of Dependabot PR #20 (52 dependency updates), dependency/CI repairs,
security verification and final local verification.

Paper trading remains the only execution mode. No real-money order path was
added. No profitability, forecast-accuracy or production-readiness claim is
made.

---

## 2. Status legend

- **Completed + verified:** implemented and exercised by local tests/checks.
- **Implemented - not fully verified:** code/configuration exists and local
  static/unit verification passed, but a required environment was unavailable
  or the workflow has not run remotely.
- **Partially implemented:** a useful slice is done, with documented gaps.
- **Not implemented:** intentionally absent or blocked.
- **Outstanding risk:** residual limitation requiring maintainer decision.

---

## 3. Phase status summary

### 3.1 Dependency and CI audit (Phase 1)

| Item | Status | Evidence / limit |
|:--|:--|:--|
| Review all 52 Dependabot PR #20 updates | Completed + verified | Reviewed PyPI `Requires-Python` metadata plus PR diff/checks; 14 target bumps require Python >=3.11, 38 are metadata-compatible with 3.10. Full table in `V1_2_0_ENGINEERING_AUDIT.md`. |
| Decide PR #20 disposition | Completed + verified | PR #20 must not be merged as-is: its target floors break the Python 3.10 compatibility contract. It remains open/unmerged. PR check outcomes: lint/compile/security(3.11) success; security(3.10)/test/smoke-api failure; docker skipped. |
| Preserve Python 3.10 compatibility | Completed + verified | `requirements.txt` keeps Python 3.10-compatible pandas/NumPy ranges with environment markers; marker tests cover 3.10.7, 3.11.9 and 3.12.9. Only Python 3.10.7 is installed locally. |
| Enable reviewed pandas 3.1.2 / NumPy 2.4.6 on Python 3.11+ | Implemented - not fully verified | Environment markers and parser tests are verified; no Python 3.11 interpreter is available locally for a real install/import run. CI security matrix targets 3.10 and 3.11, not yet executed remotely. |
| Review other 38 PR #20 updates | Completed + verified (review only) | Left at existing floors/caps; not merged or bumped to avoid landing unverified major upgrades. Existing ranges resolve newer compatible releases where allowed. |
| Adopt `actions/upload-artifact@v7` (PR #19) | Implemented - not fully verified | PR #19 remote checks all succeeded; workflow updated on both uploads. Local YAML parse succeeded; updated workflow has not run remotely. |
| Dependency security audit | Completed + verified locally on Python 3.10.7 | `scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt` exit 0 after marker edit: 277 resolved dependencies, 0 actionable advisories, 93 non-actionable advisories blocked on Python 3.10 (filelock 44, pillow 42, soupsieve 3, tornado 4). Python 3.11 audit not run locally; CI `security` matrix is configured for both versions. |
| Fix CI workflow issues | Implemented - not fully verified | Added `typecheck` (incremental mypy), `sast` (Bandit + detect-secrets), Docker runtime smoke (`compose up` + `/healthz` polling + teardown) and upload-artifact v7. YAML parsed; jobs `lint, typecheck, compile, test, smoke-api, security, sast, docker`. Not executed on GitHub Actions for these commits. |
| Docker healthcheck after auth hardening | Completed + verified locally | SEC-1 broke the old unauthenticated healthcheck against `/api/monitoring/components/status`; added minimal unauthenticated `GET /healthz` returning `{"status":"ok"}` outside `/api/` and `/admin/`, updated `Dockerfile` healthcheck and `DEPLOYMENT.md`, added regression test. |

### 3.2 15-agent council integration (Phase 2)

| Item | Status | Evidence / limit |
|:--|:--|:--|
| Default live path uses 15-agent `CouncilOrchestrator` + mandatory `SignalIntegrityGate` | Completed + verified | `signal_generator.py`, `council_v2.py`; `tests/unit/test_live_council_v2_integration.py` and full suite. Legacy 6-agent path only via explicit `council_v2_enabled=false`. |
| Fail-closed HOLD when council/gate unavailable or uncalibrated | Completed + verified | Returns HOLD/confidence 0; `_predict_meta_probability` requires `calibrated=True` and `model_version > 0`; defaults therefore reject uncalibrated models. |
| Fix `SignalIntegrityGate.validate` missing-attribute bug | Completed + verified | Constructs `CheckResult("null_attribute", ...)` properly; regression test `test_missing_required_attribute_rejected`. |
| Per-call `meta_prob`, thread-safety and attribution | Completed + verified (unit scope) | Explicit sentinel per call, lock around shared counters, thread-local symbol/timeframe context, agent attribution and gate stats. |
| Live exchange / production-model operation | Not implemented (by design / blocked) | No live exchange integration test and no trained/calibrated production meta-labeler exists; default live path intentionally emits HOLD. |

### 3.3 ML uncertainty and calibration (Phase 3)

| Item | Status | Evidence / limit |
|:--|:--|:--|
| Gaussian-NLL uncertainty training + clamped log-variance | Completed + verified (mechanics) | `ml_trainer.py`; `tests/unit/test_ml_uncertainty.py` (17 passed in targeted run; included in full suite). |
| Chronological OOS guard and calibration metrics | Completed + verified (mechanics) | Non-chronological loader rejected by default; Gaussian NLL, coverage, coverage error, interval Brier, mean std, sample count; calibrator Brier/ECE. |
| Chronological heterogeneous ensemble meta/calibration split | Completed + verified (mechanics) | Earlier slice for Ridge meta-learner, later slice for conformal residuals; split metadata saved/loaded. |
| QA-2 timezone normalization; `should_retrain` fix | Completed + verified | Aware datetimes normalized before `datetime64[us]`; regression tests in suite. |
| Production training/calibration on real market history | Not implemented / outstanding risk | No empirical accuracy, calibration curve or profitability study was run. Untrained/uncalibrated artifacts remain untrustworthy. |

### 3.4 Security (Phase 4)

| Item | Status | Evidence / limit |
|:--|:--|:--|
| Socket.IO authentication (SEC-1) | Completed + verified locally | Token auth via auth payload/query/header with constant-time compare, tracked socket IDs, unauthorized rejection, tokenless loopback same-origin only when `FINAPI_TOKEN` unset; dashboard bootstraps token. |
| HTTP rate limiting (SEC-2) | Completed + verified locally | In-process per-client sliding window on `/api/` and `/admin/`, before auth; 429 + `Retry-After`. Single-process limitation documented. |
| SAST and secret scanning (SEC-3) | Completed + verified locally | Bandit high-severity/high-confidence gate exit 0, 0 high findings; 5 high findings fixed with `usedforsecurity=False` for non-cryptographic MD5 and `autoescape=True`; detect-secrets scan of 321 tracked/new project files clean (0 findings) after documented narrow exclusions; `scripts/check_secrets_scan.py` exit 0. |
| Dashboard auth audit | Completed + verified locally | Origin/Referer exact loopback matching (no substring bypass), bearer token on `/api/` and `/admin/`, no token-prefix logging, authenticated Socket.IO, health check endpoint exposes only status. Residual local-storage token tradeoff documented. |
| Remote SAST/secret-scan CI jobs | Implemented - not fully verified | Workflow jobs added and parsed; not run on GitHub Actions yet. |
| Full DAST/fuzzing or distributed rate limiting | Not implemented | Out of scope; rate limiter is single-process best effort; use TLS reverse proxy for networked deployments. |

### 3.5 Market data and risk (Phase 5)

| Item | Status | Evidence / limit |
|:--|:--|:--|
| Binance WebSocket streaming wired with REST fallback (DATA-1) | Completed + verified (unit/deterministic fixtures) | `ws_streamer.py`, `data_collector.py`, `main.py`; fresh WS frames preferred; REST fallback; rolling `ws_live_{symbol}_{tf}.csv`. No live Binance connectivity test was run. |
| Feed health fail-safe and stale protection (DATA-2) | Completed + verified (unit) | Starts DEGRADED; LIVE only on WS event; REST fallback DEGRADED, REST failure STALE. |
| Candle completeness, ordering, duplicate/gap gate (DATA-3) | Completed + verified | Hard pre-signal gate rejects stale, future-dated, insufficient, duplicate, out-of-order and gapped candles; configurable thresholds. |
| Remove stale feature CSV fallback (SIG-1) | Completed + verified | Live fetch failure returns no signal instead of stale CSV. |
| Sector/geographic/asset-class/correlation limits (RISK-1) | Completed + verified | Enforced pre-trade with fail-closed validation and conservative correlation defaults when no matrix is supplied. |
| Close-path clamp and optional circuit breaker (RISK-2) | Completed + verified | Opposite-side close approvals exempt from open limits; clamp preserved; breaker fail-closed when configured; mock risk approval fallback removed from `main.py`. |
| Net-realized PnL on all exit paths; `pnl_percent` docs (QA-3) | Completed + verified | Stop/take-profit/max-hold path now persists net realized PnL and documented formula; regression test added. |
| Live exchange / network reliability | Implemented - not fully verified | Network calls not exercised; exchange latency, disconnects and rate limits unverified. |
| Margin/borrow/short-locate model (RISK-3) | Not implemented | Paper-only limitation. |

### 3.6 Backtest, monitoring, performance and quality gates

| Item | Status | Evidence / limit |
|:--|:--|:--|
| Backtest look-ahead fix retained + CVaR/baseline/execution metadata (DOC-2) | Completed + verified | Default next-bar-open; legacy same-bar-close explicit; CVaR 95/99, buy-and-hold baseline, execution-assumption comparison and caveat documented; `tests/unit/test_backtest_integrity.py` (10 passed targeted). |
| Batched monitoring writes (PERF-1) | Partially implemented (correctness verified, no benchmark) | Queue drains and groups same-SQL writes with `executemany`, single commit per batch, per-item fallback; tests verify grouping/persistence. No controlled before/after timing benchmark was measured. |
| Dashboard missing-data placeholders (UI-1) | Completed + verified | Missing values shown explicitly; non-finite equity points filtered; dashboard/API/browser subset 106 passed earlier (includes real Chromium tests). |
| Socket.IO broadcast/auth tests (UI-2) | Completed + verified | `tests/unit/test_security_hardening.py` (13 passed targeted; in full suite). |
| QA-1 incremental strict mypy gate | Partially implemented | Gate covers `monitoring_system/rate_limiter.py`, `signal_integrity_gate.py`, `meta_labeler.py`; local mypy success (3 files). Legacy typing debt outside these modules remains. |
| PERF-2 `/api/monitoring/system-health` regression | Not implemented / unverified | Prior noisy benchmark finding not re-benchmarked; no conclusion. |

### 3.7 Full verification (Phase 6)

Local final results are recorded in `TEST_VERIFICATION_REPORT.md`:

- Full pytest (3 CLI smoke files excluded, matching CI): **870 passed, 8
  warnings in 382.43 s (0:06:22)** on Python 3.10.7 / Windows.
- Targeted requirements-marker + monitoring-auth run: **30 passed in 16.90 s**.
- `ruff check .`: All checks passed; `py_compile main.py` and `compileall` exit
  0; `scripts/import_smoke.py`: 20 core modules imported.
- Incremental strict mypy: Success on 3 source files.
- Bandit `-lll -iii`: exit 0, 0 high findings (broader `-ll -ii` scan reports 60
  medium / 210 low findings, not CI-gated).
- detect-secrets + `scripts/check_secrets_scan.py`: clean, 0 findings.
- Dependency audit: exit 0, 277 resolved, 0 actionable, 93 Python-3.10-blocked
  advisories.
- CI YAML parse: succeeded with 8 jobs as listed above.

**Not verified:** remote GitHub Actions runs for these commits; local Docker
build/runtime (`docker` CLI unavailable); local PostgreSQL/TimescaleDB runtime
(no local server); Python 3.11 runtime install; live exchange feeds; real-data
ML training/calibration; PERF-1 timing benchmark.

---

## 4. Architecture (current state)

```text
External data (Binance REST/WebSocket, Yahoo fallback, news/sentiment)
        |
        v
DataCollector + BinanceWSStreamer
  - WS lifecycle/status callbacks, rolling ws_live_{symbol}_{tf}.csv
  - REST automatic fallback; feed health starts DEGRADED until WS updates
        |
        v
SignalGenerator
  - hard candle integrity gate: freshness, ordering, duplicates, gaps (DATA-3)
  - no stale feature CSV fallback (SIG-1)
  - default live path: 15-agent CouncilOrchestrator + SignalIntegrityGate
  - fail closed to HOLD / confidence 0 when council or calibrated meta-labeler
    is unavailable
  - legacy 6-agent path only with explicit council_v2_enabled=false
        |
        v
RiskManager
  - duplicate, exposure, capital, daily/weekly loss, drawdown limits
  - sector/geographic/asset-class/correlation limits (RISK-1)
  - optional fail-closed circuit breaker; opposite-side close clamp
        |
        v
PaperTradingEngine
  - simulated fills, fees/slippage, net-realized PnL persisted on both exit
    paths; pnl_percent = realized_pnl / entry_notional
        |
        v
SQLite / TimescaleDB (DatabaseWriterQueue batch writes) + monitoring API
  - authenticated Socket.IO, per-client HTTP rate limiter, /healthz liveness
  - Flask dashboard with explicit missing-data placeholders
```

---

## 5. Files changed

See `V1_2_0_ENGINEERING_AUDIT.md` for the complete file-to-commit mapping.
Commits touch runtime and monitoring code, tests, dependency files,
CI/Dockerfile, documentation and reports. No file under `main` was modified;
`main` still points at `3858115`.

---

## 6. Outstanding risks and readiness

**Is FinSight ready for v1.2.0 release? No.**

The engineering branch is ready for maintainer review and, only with
authorization, push/PR/CI execution. Release blockers are:

1. No remote CI run yet on these commits (including Python 3.11 dependency
   audit, TimescaleDB test job, SAST/secret scan and Docker runtime smoke).
2. Docker runtime smoke (`docker compose up` + `/healthz`) is configured in CI
   but not executed locally or remotely.
3. PostgreSQL/TimescaleDB E2E has not run for v1.2.0.
4. Python 3.11 install/import/audit of the new markers has not run locally.
5. No production-trained/calibrated ML model; default live path intentionally
   fails closed to HOLD.
6. Live exchange feed behavior and performance benchmark for PERF-1 are not
   verified.

Detailed open items are in `UPDATED_REMAINING_ISSUES.md`; security findings are
in `SECURITY_AUDIT.md`.
