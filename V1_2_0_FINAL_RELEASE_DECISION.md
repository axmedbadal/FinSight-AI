# FinSight AI v1.2.0 - Final Release Decision

**Decision date:** 2026-12-31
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
| B4/B5/B6 hardening and real-history validation commit | `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` |
| Release documentation | Documentation-only commit on top of `09dd56a` on the same branch |
| `main` / `origin/main` | `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged; not modified) |
| Draft PR | #21 - open, `draft: true`, `merged: false`, base `main`, head `09dd56a`; not marked ready and not merged |
| Tags / releases / deployments | No `v1.2.0` tag, GitHub release, production deployment, or real-money trading enabled |

Only `origin/v1.2.0-deps-ci-hardening` was pushed. No force-push was used.
Trading strategies, signals, position sizing, risk calculations, and model
logic were not modified; the ML validation code is standalone research code and
is not wired into the live trading path.

---

## 2. Latest CI and verification evidence

### 2.1 Final code/CI verification run

**GitHub Actions run `52970322759`** ([run URL](https://github.com/axmedbadal/FinSight-AI/actions/runs/52970322759)):

- Head commit: `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3`
- Event: `pull_request`
- Status: **completed - success** (created `2026-12-31T13:08:46Z`, completed `2026-12-31T13:27:18Z`)
- Job matrix: all **12/12 jobs succeeded**: `lint`, `typecheck`, `compile`, `sast`, `security (3.10)`, `security (3.11.18)`, `smoke-api (3.10)`, `smoke-api (3.11.18)`, `test (3.10)`, `test (3.11.18)`, `migration-integration`, `docker`.

Evidence collected from this run (see `FINAL_VERIFICATION_REPORT.md` for exact
job IDs, logs, and artifacts):

- `test (3.10)` and `test (3.11.18)`: **1031 passed, 6 skipped** on both
  interpreters (4 warnings on 3.10, 39 on 3.11.18).
- `smoke-api (3.10)` and `smoke-api (3.11.18)`: **33 passed, 2 skipped** each.
- `migration-integration`: **53 migration unit tests**, **1 encoded `DATABASE_URL`
  credential integration test**, **17 plain PostgreSQL integration tests**,
  **5 genuine TimescaleDB integration tests**; all passed against the
  digest-pinned `timescale/timescaledb:2.32.3-pg16` service.
- `sast`: Bandit high/high passed; detect-secrets **0 files with findings**
  (artifact `detect-secrets.json` has empty `results`).
- `docker`: built the hardened image on the refreshed
  `python:3.11.18-slim-trixie` base; verified `/healthz` and `/readyz`,
  container `healthy`, non-root uid `10001`, no `gcc`, PostgreSQL/TimescaleDB
  backend selection and connectivity, DB-outage fail-closed behavior
  (`/readyz` 503, `/healthz` 200, container `unhealthy`, no SQLite fallback)
  and recovery to ready/healthy; Trivy full audit and fixable gate passed
  (**Python packages 0 HIGH/CRITICAL**, **Debian 13.8 OS 66 HIGH, 0 CRITICAL,
  all unfixed**); built-image check confirmed 189 distributions with runtime
  `pip`/`lightgbm` absent and `setuptools` present; builder `pip check` clean;
  artifact uploaded (`18332159055`).
- `security (3.10)` and `security (3.11.18)`: dependency audit gate passed with
  **0 actionable** (installable) vulnerabilities on both Python environments;
  all remaining advisories are blocked by unavailable Python-compatible or
  unreleased fixes and are reported, not suppressed:
  - Python 3.10: 294 resolved deps, 96 blocked advisories (filelock 44,
    pillow 43, tornado 4, soupsieve 3, transformers 1, bleach 1).
  - Python 3.11.18: 291 resolved deps, 1 blocked advisory (`pillow 13.0.0`,
    CVE-2026-137940, no patched release).

### 2.2 Verification run history (iterative fixes)

| Run | Commit | Result | Notes |
|:--|:--|:--|:--|
| `52740343989` | `3678c21` | failure (2 jobs) | `sast` found 5 detect-secrets false positives (fixed `cb5c3ff`); `docker` failed only on fixable Trivy Python findings (5 HIGH) in packaging tools. |
| `52745686833` | `cb5c3ff` | failure (1 job) | 11/12 jobs passed; `docker` failed only on remaining system `setuptools 70.3.0` (CVE-2025-47273, fixed 78.1.1). Fixed in `cca8880`. |
| `52748828935` | `cca8880` | failure (1 job) | 11/12 jobs passed; `docker` fixable gate still failed on 1 HIGH because Trivy reported `setuptools 70.3.0` from metadata vendored in the remaining `/opt/venv` `pip`. Fixed in `8bbe2b0` by removing runtime pip and running `pip check` in the builder. |
| `52819847738` | `8bbe2b0` | success (12/12 jobs) | Prior final verification run on Python 3.11.15/bookworm; 1018 passed, 6 skipped; Debian OS 90 unfixed (88 HIGH, 2 CRITICAL). |
| `52970322759` | `09dd56a` | success (12/12 jobs) | Current final code/CI verification run on Python 3.11.18/trixie; 1031 passed, 6 skipped; Python package findings 0; Debian OS 66 HIGH, 0 CRITICAL, unfixed. |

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
| B4 | Dependency audits, base/CI refresh, advisory handling | **PARTIALLY RESOLVED - RESIDUAL RISK OPEN** | LightGBM removed after import/runtime checks; explicit Python-version floors; base upgraded to pinned `python:3.11.18-slim-trixie`; CI matrix 3.11.15 -> 3.11.18; pip-audit **0 actionable** on 3.10 and 3.11.18; built-image Python findings **0**; Debian OS findings reduced **90 (88 HIGH, 2 CRITICAL) -> 66 HIGH, 0 CRITICAL** (all unfixed); proposed Python support/refresh policy added to `SECURITY.md`. | Remaining non-actionable advisories are not suppressed: Python 3.11.18 has 1 no-fix advisory (`pillow 13.0.0`, CVE-2026-137940); Python 3.10 has 96 blocked advisories whose fixes require Python >=3.11 (94) plus 2 no-fix; built image has **66 unfixed Debian 13.8 OS HIGH findings** with no fixed package version available at scan time. Proposed policy is not approved and maintainer risk acceptance is not recorded. |
| B5 | Public market-data connectivity, parsing, stale/invalid data, REST fallback | **PARTIALLY RESOLVED - RESIDUAL RISK OPEN** | `ws_streamer.py` validates kline values/timestamps, marks stale/future/malformed data `DEGRADED`, requires valid fresh data before `LIVE`, clears socket on exit for REST fallback, resets backoff after healthy session; `data_collector.py` checks Yahoo circuit before rate-limit token. 28 contract + 14 WS + 37 resilience tests pass; REST 429 retry/breaker/fallback and HOLD gate tested with mocks; optional unauthenticated live probe **3 passed in 12.60 s** (2026-12-29; not rerun this pass). | Mocked tests are not production reliability; single live connectivity probe does not establish production reliability, long-run reconnection, latency, or exchange SLA; live probe is optional and not a CI gate. No real-money orders were placed or enabled. |
| B6 | Historical data quality, leak-free splitting, calibration, regime metrics, realistic cost-aware OOS backtests | **PARTIALLY RESOLVED - RESIDUAL RISK OPEN** | Standalone `ml_validation.py` + runner; 33 tests; chronological/walk-forward leakage guards; Brier/ECE/precision/recall/regime metrics; uncertainty diagnostics; transaction cost/slippage/execution delay backtests; fail-closed `HOLD` unless calibrated with version > 0, then `PAPER_SIGNAL` only; tracked 8760-row real 2025 BTCUSDT 1h dataset with 12 verified archive checksums and manifest; OOS n=5792 accuracy 0.51899 (majority 0.50432), Brier 0.24982, Brier skill 0.00066, ECE 0.00423; `profitability_claim: false`. | OOS skill is marginal/no skill; single symbol/year and simple baseline; no approved production model/version, calibration sign-off, or profitability evidence; cost-aware OOS SMA backtest mean -37.91%. |
| B7 | Non-root runtime, minimal runtime deps, pinned base/database digests, secure container config | **RESOLVED** | Multi-stage image pinned by digest to `python:3.11.18-slim-trixie`; runtime non-root uid/gid `10001`, minimal runtime libraries, no `gcc`, system packaging tools/ensurepip and runtime pip removed; TimescaleDB pinned to `2.32.3-pg16` by digest; compose uses `cap_drop: ALL`, `no-new-privileges`, `init: true`, tmpfs `/tmp`, named volumes. CI verifies uid `10001` and absence of `gcc`. | Root filesystem is intentionally writable because `/api/settings` atomically rewrites `/app/config.json`; read-only rootfs is documented as incompatible rather than enabled. Docker verification is remote CI only. |

---

## 4. Security and dependency audit summary

- **Bandit:** high/high clean in CI `sast`; local high-severity gate clean
  (pre-existing Low B311/B110 remain in an unfiltered local scan).
- **detect-secrets:** clean in CI `sast` (0 findings); initial false positives
  replaced with scanner-safe placeholders; new manifest uses scanner-safe
  grouped checksums; targeted local scan of manifest+CSV 0 findings. A
  full-repo local scan previously hung and was terminated; CI is authoritative.
- **pip-audit (CI artifacts, run `52970322759`):**
  - Python 3.10: 294 resolved dependencies, 96 advisories, **0 actionable**,
    96 blocked (94 fixed releases require Python >=3.11; 2 no-fix: `pillow`
    CVE-2026-137940 and `bleach` GHSA-g75f-g53v-794x).
  - Python 3.11.18: 291 resolved dependencies, 1 advisory, **0 actionable**,
    1 blocked (`pillow 13.0.0`, CVE-2026-137940, no patched release published).
  - Artifacts: `pip-audit-report-3.10` ID `18332361222`,
    `pip-audit-report-3.11.18` ID `18332176241`.
- **Built-image Trivy (`v0.77.0`, HIGH/CRITICAL):**
  - Python packages: **0 findings** on `09dd56a` (0 on `8bbe2b0`; down from
    5 HIGH at `3678c21` after packaging upgrades/removal and runtime pip
    removal).
  - Debian 13.8 OS on `09dd56a`: **66 unfixed findings** (66 HIGH, 0 CRITICAL);
    no fixed package version listed at scan time (statuses affected/fix_deferred).
    This improves on Debian 12.15 on `8bbe2b0` (90 unfixed: 88 HIGH, 2 CRITICAL).
    Findings are documented, not suppressed; CI still fails on any fixable
    HIGH/CRITICAL finding. Artifact `trivy-image-audit` ID `18332159055`.
- **Secret handling:** no credentials, tokens, private keys, or connection
  strings with credentials are printed in HTTP responses, logs, or reports.
  Error messages redact credentials. `.env` was not read or committed.
- **Proposed security policy:** `SECURITY.md` contains a proposed Python
  support and security-refresh policy (recommended production Python 3.11.18;
  Python 3.10 compatibility-only with blocked advisories tracked; monthly and
  7-day CVE/base-image refresh; no automatic risk acceptance). It is not yet
  approved by maintainers.

---

## 5. Remaining release blockers and decisions required

Release remains **NOT READY FOR RELEASE** until maintainers explicitly resolve
or accept:

1. **B4 residual dependency/OS risk acceptance and policy:** record a documented
   decision for the 66 unfixed Debian 13.8 HIGH findings, the no-fix `pillow`
   advisory on Python 3.11.18, and the 96 blocked Python 3.10 advisories
   (patched releases require Python >=3.11 or are unavailable). Approve or
   revise the proposed Python support/security-refresh policy and define
   base-image refresh/monitoring ownership.
2. **B5 production market-data reliability evidence:** define and run longer
   soak/outage/rate-limit/latency validation with real disconnect/rate-limit
   drills beyond mocked tests and the earlier single connectivity probe;
   document monitoring/alerting and provider fallback expectations.
3. **B6 real-history production ML validation:** the tracked real-history study
   exists but shows marginal/no Brier skill (0.00066), narrow accuracy edge
   (0.51899 vs 0.50432 baseline), single symbol/year, and negative cost-aware
   SMA OOS return (-37.91%). Decide whether further modeling/validation is
   required; keep uncalibrated/unversioned outputs on `HOLD` until an approved
   production model exists. No profitability claim is justified.
4. **Environmental verification gap:** Docker/TimescaleDB runtime and image
   scans were verified only in remote GitHub Actions (no local Docker engine
   available).
5. **PR/release governance:** PR #21 remains draft and unmerged; marking ready,
   merging, tagging, releasing, or enabling live trading requires separate
   explicit authorization.

---

## 6. Final decision

**NOT READY FOR RELEASE.** The engineering blockers B1, B2, B3, and B7 are
resolved with local and remote CI evidence. B4, B5, and B6 have substantive
implemented controls, passing tests, and improved evidence (new base image with
reduced OS findings, expanded deterministic feed tests, reproducible
real-history ML validation), but retain unresolved residual risk and missing
production evidence that require documented maintainer decisions before any
v1.2.0 release. No tag, release, deployment, merge, or real-money trading is
authorized by this report.
