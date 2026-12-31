# v1.2.0 Release Blocker Report

**Date:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`)
**Verification commits:** `3678c21c1469b8f8addb4d90f303501e55417d4e` (implementation), `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4` (packaging/secret-scan fix), `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3` (runtime image cleanup), `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` (runtime pip removal and builder dependency check), `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` (B4 base/CI refresh, B5 feed hardening, B6 real-history validation)
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Draft PR:** #21 open, draft, unmerged
**Latest verified CI run:** `52970322759` on `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` -
[run URL](https://github.com/axmedbadal/FinSight-AI/actions/runs/52970322759), **12/12 jobs success**
**Release verdict:** **NOT READY FOR RELEASE**

This report supersedes the 2026-12-30 reconciliation blocker snapshot. B1, B2,
B3, and B7 remain implemented and verified on the refreshed image/CI matrix.
B4, B5, and B6 have advances (base/CI refresh and proposed policy; expanded
market-data lifecycle tests; tracked real-history ML evaluation) but still
retain residual risks or missing production evidence. No trading strategy,
signal, sizing, risk calculation, or model logic was changed; paper-only and
fail-closed behavior is preserved.

---

## 1. Workstream status summary

| ID | Workstream | Status | Verification evidence | Remaining limitation |
|:--|:--|:--|:--|:--|
| B1 | Dockerfile `HEALTHCHECK` and runtime health | **RESOLVED** | CI `docker` job verifies `/healthz` + `/readyz` 200, container `healthy`, DB outage produces `/readyz` 503 + `/healthz` 200 + container `unhealthy`, recovery returns to healthy. | Remote CI verification only; no local Docker engine. |
| B2 | DB readiness, backend selection, fail-closed persistence | **RESOLVED** | `check_database_readiness()` + `/readyz` sanitized 200/503; `/healthz` liveness unchanged; explicit backend selection; PostgreSQL outage raises `DatabaseUnavailableError` with no SQLite fallback/file creation; `PaperTradingEngine.execute_signal` re-raises persistence failure. 29 dedicated unit tests + CI outage/recovery steps. | Local SQLite default remains for explicit local development/tests. |
| B3 | Secure `DATABASE_URL` encoding and malformed URL handling | **RESOLVED** | Structured `DB_*` env builds percent-encoded DSN (`@ : / # %` and Unicode); malformed URLs rejected without echoing credentials; credentials redacted; CI `migration-integration` includes real connection test with encoded reserved-character password. | Production secret-manager wiring is deployment-specific and documented, not bundled. |
| B4 | Dependency audits, base/CI refresh, advisory handling | **PARTIALLY RESOLVED - OPEN RESIDUAL RISK** | Unused LightGBM removed; explicit Python-version floors/markers; base upgraded to digest-pinned `python:3.11.18-slim-trixie`; CI matrix 3.11.15 -> 3.11.18; pip-audit **0 actionable** on Python 3.10 and 3.11.18; built-image Python HIGH findings remain **0**; Debian OS findings reduced 90 (88 HIGH, 2 CRITICAL) -> **66 HIGH, 0 CRITICAL** (all unfixed); proposed Python support/security-refresh policy added to `SECURITY.md`. | 66 unfixed Debian OS HIGH findings; 1 no-fix `pillow` advisory on Python 3.11.18; Python 3.10 has 96 blocked advisories requiring Python >=3.11 or no fix. Proposed policy not approved and maintainer risk acceptance not recorded. |
| B5 | Market-data connectivity, validation, fallback | **PARTIALLY RESOLVED - OPEN RESIDUAL RISK** | `ws_streamer.py` value/timestamp validation, stale/future/malformed `DEGRADED` handling; connection `LIVE` requires valid fresh data; socket handle cleared on exit for REST fallback; malformed JSON counted; backoff resets after healthy session; Yahoo breaker check precedes rate-limit token; 28 contract + 14 WS + 37 data-feed resilience tests; optional live probe (2026-12-29) **3 passed** unauthenticated, no orders. | Mocked validation is not production reliability/SLA/soak evidence; single old live probe is connectivity only; no prolonged real disconnect/rate-limit/latency testing; live test is optional and not in required CI gate. |
| B6 | ML validation framework and realistic backtests | **PARTIALLY RESOLVED - OPEN RESIDUAL RISK** | Standalone `ml_validation.py` + `scripts/run_ml_validation.py`; 33 tests; chronological/walk-forward leakage guards; Brier/ECE/precision/recall/regime metrics; cost-aware OOS backtests; fail-closed `HOLD` unless calibrated (`model_version > 0`), then `PAPER_SIGNAL` only; tracked 8760-row real 2025 BTCUSDT 1h dataset with 12 verified archive checksums; OOS n=5792: accuracy 0.51899 vs majority 0.50432, Brier 0.24982, Brier skill 0.00066, ECE 0.00423; `profitability_claim: false`. | Marginal/no predictive skill, single symbol/year, simple baseline; no approved production model/version or calibration sign-off; cost-aware OOS SMA backtest mean -37.91%; no profitability evidence. |
| B7 | Container hardening and pinned images | **RESOLVED** | Multi-stage digest-pinned `python:3.11.18-slim-trixie`; non-root uid/gid `10001`; runtime libs limited to `ca-certificates libgomp1 libpq5`; no `gcc`; system packaging tools/ensurepip and runtime pip removed, builder `pip check` clean; TimescaleDB pinned `2.32.3-pg16` by digest; compose `cap_drop: ALL`, `no-new-privileges`, `init: true`, tmpfs `/tmp`; CI verifies non-root and no `gcc`. | Root filesystem writable by design because `/api/settings` atomically rewrites `/app/config.json`; documented exception. Remote CI Docker only. |

---

## 2. Blocker details and closure criteria

### B1 - Dockerfile healthcheck (RESOLVED)

- `Dockerfile` `HEALTHCHECK` calls `/readyz`, not `/healthz`, so a DB-dependent
  container reports unhealthy when persistence is unavailable.
- `docker-compose.yml` app healthcheck also calls `/readyz`.
- CI `docker` job on run `52970322759` verified healthy start, `healthz` and
  `readyz` responded, DB outage `readyz during outage: 503`, `healthz` 200
  liveness preserved, container `unhealthy`, and recovery `readyz recovered:
  200` and container health recovered.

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
  a reserved-character password, confirming real connection and `SELECT`
  (`1 passed` on run `52970322759`).

### B4 - Dependency audits and residual advisories (PARTIAL / OPEN RISK)

Completed:

- Removed unused `lightgbm>=4.6.0` after repository search confirmed no tracked
  import/runtime usage; requirement tests assert removal and built-image check
  confirms lightgbm is absent.
- Added/maintained Python-version-specific security floors and markers
  (`pillow`, `soupsieve`, `filelock`, etc.) and verified both Python 3.10 and
  3.11.18 CI environments; updated floor comments for Python 3.11-only fixes.
- Refreshed container base from `python:3.11.15-slim-bookworm` to
  `python:3.11.18-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d`
  and updated CI matrix/reference interpreter to Python 3.11.18.
- Proposed Python support/security-refresh policy added to `SECURITY.md`
  (recorded 2026-12-31; status: proposed for maintainer approval, does not
  accept risk on behalf of maintainers).
- CI dependency audit (pip-audit):
  - Python 3.10: 294 resolved dependencies, 96 advisories, **0 actionable**,
    96 blocked (filelock 44, pillow 43, tornado 4, soupsieve 3, transformers 1,
    bleach 1); blocked reasons: patched release requires Python >=3.11 (94) or
    no patched release published (2: pillow CVE-2026-137940, bleach
    GHSA-g75f-g53v-794x).
  - Python 3.11.18: 291 resolved dependencies, 1 advisory, **0 actionable**,
    1 blocked (`pillow 13.0.0`, CVE-2026-137940, no patched release published).
- Built-image Trivy audit (HIGH/CRITICAL):
  - Python packages: 5 HIGH at `3678c21` (jaraco.context 5.3.0 -> 6.1.0,
    setuptools 70.3.0 -> 78.1.1, wheel 0.45.1 -> 0.46.2 across system/venv
    copies), 1 HIGH at `cb5c3ff` (setuptools 70.3.0 system copy), 1 HIGH at
    `cca8880` (pip-vendored metadata reporting setuptools 70.3.0), **0 after
    `8bbe2b0`**, and **0 on new `09dd56a` base** (runtime `/opt/venv` pip
    removed; builder `pip check` clean).
  - Debian 12.15 OS on `8bbe2b0`: **90 unfixed findings** (88 HIGH, 2 CRITICAL:
    `libsqlite3-0` CVE-2025-7458 and `zlib1g` CVE-2023-45853).
  - Debian 13.8 OS on `09dd56a`: **66 unfixed findings** (66 HIGH, 0 CRITICAL),
    no fixed package version listed in the scan (`affected`/`fix_deferred`).
    CI fails on fixable HIGH/CRITICAL findings and uploads the full report
    artifact (`18332159055`); unfixed findings are visible, not suppressed.

Still open:

- Maintainer must explicitly approve/revise the proposed Python support and
  security-refresh policy, document risk acceptance/mitigation for the 66
  unfixed Debian OS findings and the Python no-fix/blocked advisories, and
  decide whether Python 3.10 remains supported given fixes require Python
  >=3.11.
- Base image digest refresh and advisory monitoring cadence must be owned and
  followed by maintainers.

### B5 - Market data reliability (PARTIAL / OPEN RISK)

Completed:

- `ws_streamer.py` validates numeric OHLCV, finite values, positive prices,
  non-negative volume, `high >= low`, valid timestamps; rejects stale klines
  (`age > interval * 2`) and far-future timestamps (`> 60 s`), reports
  `DEGRADED`, and does not emit invalid candles as valid data.
- Connection liveness is data-driven: after a WebSocket handshake it reports
  `DEGRADED connected_awaiting_data` and enters `LIVE` only after accepting a
  valid fresh kline; a connect-and-close endpoint cannot be reported `LIVE`.
- `_ws` is cleared in `finally` when the socket exits/errors so `is_connected`
  is false during reconnect backoff and REST fallback is not suppressed.
- Malformed JSON/Unicode decode errors count toward `malformed_messages`
  (threshold 3 -> `DEGRADED`) and reset on a valid candle.
- Reconnect backoff restarts from base delay after a healthy session; capped
  exponential backoff remains for prolonged failures.
- `data_collector.py` checks Yahoo circuit-open before consuming/waiting on
  rate-limit tokens; token release on retry/error is preserved.
- `tests/unit/test_market_data_contract.py` (28 tests) covers parsing,
  malformed/stale/future rejection, connection liveness, subscriptions,
  prolonged capped exponential backoff (1, 2, 4, 8, 16, 32, 60, 60 s), backoff
  reset, malformed JSON threshold/reset, REST 429 retry/backoff, Yahoo circuit
  breaker/token handling, REST fallback status when socket handle clears,
  signal gate rejecting stale/invalid data to `HOLD`, and invalid row dropping.
- `tests/unit/test_ws_streamer.py` (14 tests) uses current-clock timestamps;
  `tests/unit/test_data_feed_resilience.py` (37 tests) updated for
  connected-awaiting-data status. Combined targeted six-file suite: **145 passed
  in 12.16 s**.
- Optional unauthenticated public connectivity probe
  (`tests/integration/test_live_market_data_connectivity.py`) ran locally on
  2026-12-29: **3 passed in 12.60 s** - Binance public REST klines, Binance
  public WebSocket kline subscription/parsing, and Yahoo public chart endpoint.
  No credentials, private API, or order execution used. It was not rerun in the
  `09dd56a` pass.

Still open:

- Single connectivity success is not production reliability evidence; no soak,
  prolonged real disconnect, rate-limit pressure, latency, or SLA validation
  was performed.
- Probe depends on external network and remains optional (not a required CI
  gate); deterministic mocked tests are the CI gate.
- Operator monitoring/alerting and provider fallback expectations remain to be
  documented/validated for production.

### B6 - ML validation and backtesting (PARTIAL / OPEN RISK)

Completed:

- Standalone `ml_validation.py` (research-only, not wired into live trading)
  provides dataset quality checks, chronological and expanding walk-forward
  splits with leakage/order checks, chronological fit/calibration/test folds,
  leak-free directional features, Platt scaling on calibration slices,
  Brier/Brier-skill/ECE/precision/recall/F1/per-regime metrics, uncertainty
  diagnostics (Wilson/bootstrap CIs, entropy/probability spread), and
  fail-closed decision policy (`HOLD` unless calibrated with `model_version > 0`
  and finite probability above threshold; even then only `PAPER_SIGNAL`).
- `evaluate_oos_backtest`/`cost_aware_backtest` include configurable commission,
  volume-aware slippage, and execution delay; provenance marks synthetic vs
  real-history; all outputs set `profitability_claim: false`.
- 33 tests in `tests/unit/test_ml_validation_framework.py` verify hand-calculated
  metrics, split ordering/overlap rejection, leakage guards, feature
  construction, calibration gates, uncertainty, cost impact, dataset quality,
  manifest/dataset hash, and production meta-labeler uncalibrated `HOLD`.
- Reproducible real-history asset: `validation_data/BTCUSDT_1h_2025.csv`
  (tracked, 8760 rows, 2025-01-01T00:00Z..2025-12-31T23:00Z, canonical SHA-256
  `1abf09c9dd74675569de7cb5bd0f20fed4d42fd6c256fc33c4cdc59071e5a487`) with
  manifest recording source URLs, 12 monthly Binance archive checksums
  (verified against publisher `.CHECKSUM`), retrieval time, and reproduction
  command. Runner confirms manifest hash match.
- Real-history walk-forward run (2025 BTCUSDT 1h, 4 expanding folds, OOS n=5792):
  accuracy 0.51899 (majority baseline 0.50432), precision 0.52167, recall
  0.55632, F1 0.53844, Brier 0.24982, Brier skill 0.00066, ECE 0.00423;
  calibration gate accepted only for OOS probability calibration, with
  warning of marginal/no Brier skill. Wilson accuracy 95% CI 0.50612-0.53184;
  bootstrap Brier 95% CI 0.24917-0.25047. All research outputs remain `HOLD`
  (`invalid_model_version` for calibrated research output because no approved
  model version exists; `uncalibrated_model` for uncalibrated output).
- Per-regime OOS results are reported in `ML_VALIDATION_REPORT.md` (VOLATILE
  n=3011 acc 0.51212 Brier skill -0.00181; TRENDING_UP n=1185 acc 0.52489
  F1 0.42138; TRENDING_DOWN n=1163 acc 0.51763; SIDEWAYS n=433 acc 0.55427
  ECE 0.03884).
- Cost-aware OOS backtest (SMA 5/20, 50% sizing, commission 0.1%, slippage 5 bps
  + impact, 1-bar delay): 460 trades; fold returns -34.56%, -32.88%, -31.93%,
  -52.28%; mean -37.91%; `profitability_claim: false`.
- Earlier synthetic fixture (mechanics only) and earlier untracked local CSV
  (-5.49% mean) remain historical context in `ML_VALIDATION_REPORT.md`; they
  are not used for any production/profitability claim.

Still open:

- Real-history evidence is limited to one symbol and one year with a simple
  logistic baseline; Brier skill is effectively zero (0.00066), accuracy is
  only ~1.5 pp above majority baseline, and 99.2% of probabilities sit near
  0.5. Calibration gate passing is not predictive skill.
- No approved production model, model version, multi-asset/multi-year study,
  live-fill/slippage measurement, or profitability evidence exists.
- Maintainers must decide whether further modeling/validation is required before
  release; uncalibrated/unversioned outputs stay `HOLD` and no profitability
  claim is made.

---

## 3. Verification and review process

- Executed workstreams with regression tests, targeted test suites,
  lint/type/compile checks, Bandit, detect-secrets, dependency audits, remote
  Docker/Compose and TimescaleDB integration jobs.
- Latest remote CI run `52970322759` on `09dd56a` passed all **12/12 jobs**,
  including both Python test/security matrices (3.10 and 3.11.18),
  migration-integration, and Docker/Trivy/non-root/outage/recovery checks.
- Local verification: full pytest 1031 passed, 9 skipped; targeted 145 passed;
  ruff/py_compile/mypy clean; `git diff --check` clean; real-history ML runner
  exit 0.
- Working tree inspected; only intended files changed; `git diff --check` clean.
- No tests deleted; no security advisories suppressed; no credentials exposed;
  no force-push; `main` untouched; PR #21 remains draft and unmerged.
- Full details, exact job results, job IDs, file list, and evidence table are in
  `FINAL_VERIFICATION_REPORT.md`. Security details are in
  `SECURITY_REMEDIATION_REPORT.md`; market data and ML evidence are in
  `MARKET_DATA_RELIABILITY_REPORT.md` and `ML_VALIDATION_REPORT.md`.

---

## 4. Decision

**NOT READY FOR RELEASE.** B1, B2, B3, and B7 are resolved. B4, B5, and B6
retain open residual risk and/or missing production evidence: unfixed OS and
dependency advisories plus an unapproved Python support/refresh policy; no
production feed soak/SLA evidence; and marginal real-history ML skill with no
approved production model or profitability evidence. No merge, tag, release,
deployment, or live-trading enablement is authorized.
