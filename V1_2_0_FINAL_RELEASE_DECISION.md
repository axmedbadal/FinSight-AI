# FinSight AI v1.2.0 - Final Release Decision

**Decision date:** 2026-12-30
**Final verdict:** **NOT READY FOR RELEASE**

> Passing CI verifies the implemented software, regression tests, container
> configuration, and scanned build artifacts. It does **not** prove trading
> profitability, production market-feed reliability, calibrated production ML
> performance, or readiness for real-money trading. Real-money trading and live
> order execution remain disabled by project scope; paper-only fail-closed
> controls are preserved.

---

## 1. Branch, commits, and PR status

| Item | Value |
|:--|:--|
| Working branch | `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`) |
| Implementation commit (B1-B7) | `3678c21c1469b8f8addb4d90f303501e55417d4e` |
| Packaging-tools / secret-scan fix commit | `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4` |
| Runtime-image packaging cleanup commit | `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3` |
| Runtime pip removal / builder dependency check commit | `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` |
| Release documentation | Documentation-only commit on top of `8bbe2b0` on the same branch |
| `main` / `origin/main` | `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged; not modified) |
| Draft PR | #21 - open, `draft: true`, `merged: false`, base `main`; not marked ready and not merged |
| Tags / releases / deployments | No `v1.2.0` tag, GitHub release, production deployment, or real-money trading enabled |

Only `origin/v1.2.0-deps-ci-hardening` was pushed. No force-push was used.
Trading strategies, signals, position sizing, risk calculations, and model
logic were not modified; the new ML validation code is standalone research
code and is not wired into the live trading path.

---

## 2. Latest CI and verification evidence

### 2.1 Final code/CI verification run

**GitHub Actions run `52819847738`** ([run URL](https://github.com/axmedbadal/FinSight-AI/actions/runs/52819847738)):

- Head commit: `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79`
- Event: `pull_request`
- Status: **completed - success** (created `2026-12-30T19:06:46Z`, completed `2026-12-30T19:24:00Z`)
- Job matrix: all **12/12 jobs succeeded**: `lint`, `typecheck`, `compile`, `sast`, `security (3.10)`, `security (3.11.15)`, `smoke-api (3.10)`, `smoke-api (3.11.15)`, `test (3.10)`, `test (3.11.15)`, `migration-integration`, `docker`.

Evidence collected from this run (see `FINAL_VERIFICATION_REPORT.md` for exact job IDs and logs):

- `test (3.10)` and `test (3.11.15)`: **1018 passed, 6 skipped** on both interpreters (4 warnings on 3.10, 39 on 3.11.15).
- `migration-integration`: **53 migration unit tests**, **1 encoded `DATABASE_URL` credential integration test**, **17 plain PostgreSQL integration tests**, **5 genuine TimescaleDB integration tests**; all passed against the digest-pinned `timescale/timescaledb:2.32.3-pg16` service.
- `sast`: Bandit passed and detect-secrets reported **0 files with findings**.
- `docker`: built the hardened image, verified `/healthz` and `/readyz`, container `healthy`, non-root uid `10001`, no `gcc`, TimescaleDB backend selection, PostgreSQL connectivity, DB-outage fail-closed behavior (`/readyz` 503, `/healthz` 200, container `unhealthy`) and recovery to ready/healthy; Trivy audit and fixable gate passed (Python packages **0 HIGH/CRITICAL**, Debian OS 90 unfixed), built-image check confirmed runtime `pip`/`lightgbm` absent and `setuptools` present, builder `pip check` clean; artifact uploaded.
- `security (3.10)` and `security (3.11.15)`: dependency audit gate passed with **0 actionable** (installable) vulnerabilities on both Python environments; all remaining advisories are blocked by unavailable Python-compatible or unreleased fixes and are reported, not suppressed.

### 2.2 Verification run history (iterative fixes)

| Run | Commit | Result | Notes |
|:--|:--|:--|:--|
| `52740343989` | `3678c21` | failure (2 jobs) | `sast` found 5 detect-secrets false positives in docs/tests (fixed in `cb5c3ff`); `docker` failed only on fixable Trivy Python findings (5 HIGH) in system/venv packaging tools. OS Debian findings were all unfixed. |
| `52745686833` | `cb5c3ff` | failure (1 job) | 11/12 jobs passed; `docker` failed only on remaining system `setuptools 70.3.0` (CVE-2025-47273, fixed 78.1.1). Fixed in `cca8880` by removing runtime system packaging tools and `ensurepip` bundles; application uses patched `/opt/venv`. |
| `52748828935` | `cca8880` | failure (1 job) | 11/12 jobs passed; `docker` fixable gate still failed on 1 HIGH because Trivy reported `setuptools 70.3.0` from metadata vendored in the remaining `/opt/venv` `pip` (`pip/_vendor/vendor.txt`). Fixed in `8bbe2b0` by removing runtime pip and running `pip check` in the builder. |
| `52819847738` | `8bbe2b0` | success (12/12 jobs) | Final code/CI verification run; see section 2.1 and `FINAL_VERIFICATION_REPORT.md`. |

Earlier database migration baseline (unchanged): CI run `52504778296` on
`b43f4a20ab74886539f38e98e17e6c007baa75fd` completed 12/12 success with
19,769/19,769 rows verified, six genuine TimescaleDB hypertables, and
idempotent rerun with 0 duplicates. See `DATABASE_MIGRATION_VERIFICATION_REPORT.md`.

---

## 3. Blocker status B1-B7

| ID | Blocker | Status | Summary evidence | Remaining limitation |
|:--|:--|:--|:--|:--|
| B1 | Dockerfile healthcheck endpoint and runtime health verification | **RESOLVED** | `HEALTHCHECK` and compose healthcheck target `/readyz`; CI verifies healthy, DB-outage unhealthy, recovery healthy plus `/healthz` 200 liveness. | Docker verification is remote CI only (no local Docker engine). |
| B2 | Readiness split and no silent SQLite fallback in PostgreSQL mode | **RESOLVED** | `/readyz` 200/503 sanitized readiness added; `/healthz` stays liveness; explicit backend selection; PG outage raises sanitized `DatabaseUnavailableError` and never creates/falls back to SQLite; paper execution re-raises DB failure (fail-closed). 29 unit tests plus full suite and CI outage check. | Local SQLite remains the explicit local-development default; production/compose requires PostgreSQL. |
| B3 | Secure full `DATABASE_URL` and reserved-character credential handling | **RESOLVED** | Structured `DB_*` env builds a percent-encoded DSN; reserved characters (`@`, `:`, `/`, `#`, `%`, Unicode) and malformed URLs tested; errors redact credentials; docs recommend structured production config. CI integration test connects with an encoded reserved-character credential. | Operators must supply secrets through environment/secret injection; no secret-manager integration is bundled. |
| B4 | Dependency audits, unused deps, advisory handling | **PARTIALLY RESOLVED - RESIDUAL RISK OPEN** | LightGBM removed after import/runtime checks; explicit Python-version floors; pip-audit **0 actionable** on 3.10 and 3.11.15; built-image Python findings reduced from 5 HIGH to **0** (packaging tools upgraded/removed in `cb5c3ff`/`cca8880` and runtime pip removed in `8bbe2b0`). | Remaining non-actionable advisories are not suppressed: Python 3.11.15 has 1 no-fix advisory (`pillow 13.0.0`, CVE-2026-137940); Python 3.10 has 96 blocked advisories whose fixes require Python >=3.11 (plus 2 no-fix); built image has **90 unfixed Debian OS HIGH/CRITICAL findings** (88 HIGH, 2 CRITICAL) with no fixed package version available at scan time. Maintainer risk acceptance and Python 3.10 support policy are not recorded. |
| B5 | Public market-data connectivity, parsing, stale/invalid data, REST fallback | **PARTIALLY RESOLVED - RESIDUAL RISK OPEN** | `ws_streamer.py` validates kline values/timestamps, marks stale/future/malformed data `DEGRADED`; 23 contract tests + 14 WS tests pass; REST 429 retry/Yahoo breaker/fallback and HOLD gate tested with mocks; optional unauthenticated live probe **3 passed in 12.60 s** (Binance REST klines, Binance WS kline parse/subscription, Yahoo chart). | A single live connectivity probe does not establish production reliability, long-run reconnection, latency, or exchange SLA; live probe is optional and not a CI gate. No real-money orders were placed or enabled. |
| B6 | Historical data quality, leak-free splitting, calibration, regime metrics, realistic cost-aware OOS backtests | **PARTIALLY RESOLVED - RESIDUAL RISK OPEN** | Standalone `ml_validation.py` + runner `scripts/run_ml_validation.py`; 25 tests; chronologic/walk-forward leakage guards; Brier/ECE/precision/recall/regime metrics; transaction cost/slippage/execution delay backtests; fail-closed `HOLD` unless calibrated with version > 0, then `PAPER_SIGNAL` only; synthetic and untracked local CSV runs marked non-real-history/`profitability_claim: false`. | No curated, tracked real historical dataset and no production model calibration/validation study were delivered. Local untracked CSV SMA backtest was negative (mean -5.49%, 4 folds); no profitability or calibrated-production-ML claim is made. |
| B7 | Non-root runtime, minimal runtime deps, pinned base/database digests, secure container config | **RESOLVED** | Multi-stage image pinned by digest to `python:3.11.15-slim-bookworm`; runtime non-root uid/gid `10001`, minimal runtime libraries, no `gcc`, system packaging tools/ensurepip removed; TimescaleDB pinned to `2.32.3-pg16` by digest; compose uses `cap_drop: ALL`, `no-new-privileges`, `init: true`, tmpfs `/tmp`, named volumes. CI verifies uid `10001` and absence of `gcc`. | Root filesystem is intentionally writable because `/api/settings` atomically rewrites `/app/config.json`; read-only rootfs is documented as incompatible rather than enabled. Docker verification is remote CI only. |

---

## 4. Security and dependency audit summary

- **Bandit:** clean in CI `sast`.
- **detect-secrets:** clean in CI `sast` (0 findings); initial false positives were replaced with scanner-safe test/example placeholders without exposing real credentials.
- **pip-audit (CI, requirements resolution):**
  - Python 3.10: 294 resolved dependencies, 96 advisories, **0 actionable**, 96 blocked (fixes require Python >=3.11 or have no released fix).
  - Python 3.11.15: 291 resolved dependencies, 1 advisory, **0 actionable**, 1 blocked (`pillow 13.0.0`, CVE-2026-137940, no patched release published).
- **Built-image Trivy (`v0.77.0`, HIGH/CRITICAL):**
  - Python packages: **0 findings** after `8bbe2b0` (was 5 HIGH at `3678c21`: `jaraco.context 5.3.0`, `setuptools 70.3.0`, `wheel 0.45.1` across system/venv copies; reduced to 1 HIGH `setuptools 70.3.0` at `cb5c3ff`; 1 HIGH pip-vendored metadata finding remained at `cca8880` and was removed with runtime pip in `8bbe2b0`).
  - Debian 12.15 OS packages: **90 unfixed findings** (88 HIGH, 2 CRITICAL: `libsqlite3-0` CVE-2025-7458 and `zlib1g` CVE-2023-45853); no fixed package version available in the configured Debian repository at scan time (Trivy statuses fix_deferred/affected/will_not_fix). These are documented, not suppressed; CI still fails on any fixable HIGH/CRITICAL finding.
- **Secret handling:** no credentials, tokens, private keys, or connection strings with credentials are printed in HTTP responses, logs, or reports. Error messages redact credentials. `.env` was not read or committed.

---

## 5. Remaining release blockers and decisions required

Release remains **NOT READY FOR RELEASE** until maintainers explicitly resolve or accept:

1. **B4 residual dependency/OS risk acceptance:** record a documented decision for the 90 unfixed Debian HIGH/CRITICAL findings, the no-fix `pillow` advisory on Python 3.11.15, and the Python 3.10 blocked advisories (patched releases require Python >=3.11). Define base-image refresh/monitoring cadence.
2. **B5 production market-data reliability evidence:** define and run longer soak/outage/rate-limit/latency validation beyond the single successful live connectivity probe; document monitoring/alerting and provider fallback expectations.
3. **B6 real-history production ML validation:** provide a curated, tracked historical dataset and execute a calibration/walk-forward/OOS validation study with realistic execution assumptions; keep uncalibrated outputs on `HOLD` until evidence exists. No profitability claim is justified.
4. **Environmental verification gap:** Docker/TimescaleDB runtime and image scans were verified only in remote GitHub Actions (no local Docker engine available).
5. **PR/release governance:** PR #21 remains draft and unmerged; marking ready, merging, tagging, releasing, or enabling live trading requires separate explicit authorization.

---

## 6. Final decision

**NOT READY FOR RELEASE.** The engineering blockers B1, B2, B3, and B7 are
resolved with local and remote CI evidence. B4, B5, and B6 have substantive
implemented controls and passing regression tests, but retain unresolved
residual risk and missing production evidence that require documented
maintainer decisions before any v1.2.0 release. No tag, release, deployment,
merge, or real-money trading is authorized by this report.
