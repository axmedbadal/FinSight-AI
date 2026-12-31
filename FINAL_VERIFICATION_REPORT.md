# Final Verification Report - v1.2.0 Release Hardening

**Date:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` (only branch pushed; `origin/v1.2.0-deps-ci-hardening`)
**Commits verified:** `3678c21c1469b8f8addb4d90f303501e55417d4e` (implementation), `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4` (packaging/secret-scan fix), `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3` (runtime image cleanup), `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` (runtime pip removal and builder dependency check), `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` (B4 base/CI refresh, B5 feed hardening, B6 real-history validation); release documentation follows as a docs-only commit on the same branch
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Draft PR:** #21 open, draft, unmerged (head `09dd56a` before docs commit)
**Final verdict:** **NOT READY FOR RELEASE** (B1/B2/B3/B7 resolved; B4/B5/B6 residual risk/missing production evidence; see section 9)

---

## 1. Workstream-by-workstream evidence table

| Workstream | Status | Files changed | Tests/verification executed | Result | Commit refs | Remaining limitations |
|:--|:--|:--|:--|:--|:--|:--|
| Migration baseline (retained) | **VERIFIED** | Migration files already in branch (no schema rewrite this pass); `DATABASE_MIGRATION_VERIFICATION_REPORT.md` addendum | CI `migration-integration` on run `52970322759`: 53 unit migration + 1 encoded DB URL + 17 plain PostgreSQL + 5 genuine TimescaleDB tests; baseline real-source rehearsal 19,769/19,769 rows | All passed; 6 genuine hypertables; idempotent rerun 0 duplicates | `b43f4a2`, verified again in `09dd56a` run `52970322759` | Real-source rehearsal was earlier local run; TimescaleDB integration remote CI only. |
| B1 Docker healthcheck | **RESOLVED** | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | CI `docker`: `/healthz` 200, `/readyz` 200, container `healthy`, DB outage -> `/readyz` 503 + `/healthz` 200 + `unhealthy`, restart -> `/readyz` 200 + `healthy` | Passed (remote CI) | `3678c21`, `cb5c3ff`, `cca8880`, `8bbe2b0`, `09dd56a` | No local Docker engine; remote CI only. |
| B2 DB readiness / fail-closed | **RESOLVED** | `db_layer.py`, `monitoring_system/monitoring_api.py`, `monitoring_system/execution_engine.py`, `config.json`, unit tests | 29 tests in `test_database_readiness_and_config.py`; full suite 1031 passed; CI outage/recovery and no-SQLite-fallback checks | Passed | `3678c21` | Local SQLite remains explicit dev default. |
| B3 Secure `DATABASE_URL` | **RESOLVED** | `db_layer.py`, `.env.example`, `README.md`, `DEPLOYMENT.md`, `CONFIGURATION.md`, `DATABASE.md`, unit/integration tests | Reserved-char/Unicode encoding, malformed URL rejection/sanitization tests; CI encoded credential connection test (1 passed) | Passed | `3678c21`, `cb5c3ff` | Secret injection mechanism is operator/deployment responsibility. |
| B4 Dependencies/audits/base refresh | **PARTIAL - RISK OPEN** | `Dockerfile`, `.github/workflows/ci.yml`, `requirements.txt`, `SECURITY.md`, `tests/test_requirements_parse.py` | Base upgraded to `python:3.11.18-slim-trixie@sha256:460ebf...`; CI matrix 3.11.15 -> 3.11.18; pip-audit 3.10: 294 deps/96 blocked/0 actionable; 3.11.18: 291/1 blocked/0 actionable; Trivy image Python 0 HIGH; Debian OS reduced 90 (88H/2C) -> **66 HIGH/0 CRITICAL, all unfixed**; builder `pip check` clean; runtime pip/lightgbm absent, setuptools present; proposed policy in `SECURITY.md` | 0 actionable; OS findings reduced, residual unfixed advisories remain | `3678c21`, `cb5c3ff`, `cca8880`, `8bbe2b0`, `09dd56a` | 66 unfixed Debian 13.8 OS HIGH; 1 no-fix pillow on 3.11.18; 96 blocked on 3.10; proposed Python/refresh policy not approved; maintainer acceptance missing. |
| B5 Market data | **PARTIAL - RISK OPEN** | `ws_streamer.py`, `data_collector.py`, `tests/unit/test_market_data_contract.py`, `tests/unit/test_data_feed_resilience.py`, `tests/unit/test_ws_streamer.py`, `MARKET_DATA_RELIABILITY_REPORT.md` | 28 contract + 14 WS + 37 resilience tests (targeted 145 passed with B6/requirements/hygiene); connection `LIVE` gated on valid fresh data; socket clear on exit; malformed JSON counted; backoff reset; Yahoo circuit-before-token; earlier optional live probe 3 passed 12.60 s (connectivity only) | Mocked contracts pass; no new live/soak run | `3678c21`, `09dd56a` | Mocked tests not production reliability; old single connectivity probe not soak/latency/SLA; live probe optional/not CI gate; no real-money orders. |
| B6 ML validation | **PARTIAL - RISK OPEN** | `ml_validation.py`, `scripts/run_ml_validation.py`, `scripts/fetch_validation_history.py`, `tests/unit/test_ml_validation_framework.py`, `validation_data/BTCUSDT_1h_2025.csv`, `validation_data/BTCUSDT_1h_2025.manifest.json`, `ML_VALIDATION_REPORT.md` | 33 tests; tracked 8760-row real 2025 BTCUSDT 1h dataset + 12 verified archive checksums; OOS n=5792: accuracy 0.51899 (baseline 0.50432), precision 0.52167, recall 0.55632, F1 0.53844, Brier 0.24982, Brier skill 0.00066, ECE 0.00423; calibration gate accepted for calibration only; cost-aware OOS SMA mean -37.91%; fail-closed HOLD | Framework passes; real-history evidence is marginal/no skill; no production model/approval | `3678c21`, `09dd56a` | Single symbol/year, simple baseline; no approved production model/calibration/profitability; 99.2% probs near threshold; maintainer decision required. |
| B7 Container hardening | **RESOLVED** | `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.github/workflows/ci.yml` | CI verifies uid 10001/euid 10001, no `gcc`, minimal runtime libs, digest-pinned images, compose hardening, builder `pip check`, runtime pip absent/setuptools present; Trivy packaging findings closed | Passed (remote CI, new trixie base) | `3678c21`, `cb5c3ff`, `cca8880`, `8bbe2b0`, `09dd56a` | Writable rootfs intentional (`/api/settings` rewrites `/app/config.json`); remote CI only. |
| CI, security, and docs | **COMPLETED** | `.github/workflows/ci.yml` and release/security docs listed in section 7 | SAST Bandit+detect-secrets; pip-audit; Trivy; final CI run `52970322759` 12/12 jobs success; `git diff --check` | See sections 2-4 | `3678c21`, `cb5c3ff`, `cca8880`, `8bbe2b0`, `09dd56a`, docs commit | PR #21 remains draft/unmerged; no tag/release. |

---

## 2. Final CI evidence

### 2.1 Run `52970322759` on `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3`

**Run URL:** https://github.com/axmedbadal/FinSight-AI/actions/runs/52970322759
**Event:** `pull_request`; **Created:** 2026-12-31T13:08:46Z; **Completed:** 2026-12-31T13:27:18Z; **Status:** completed; **Conclusion:** success; **Jobs:** 12/12 success

| Job | Job ID | Conclusion |
|:--|--:|:--|
| lint | 164004429331 | success |
| typecheck | 164004429066 | success |
| compile | 164004429030 | success |
| sast | 164004429154 | success |
| security (3.10) | 164004429184 | success |
| security (3.11.18) | 164004429296 | success |
| smoke-api (3.10) | 164004429057 | success |
| smoke-api (3.11.18) | 164004428969 | success |
| test (3.10) | 164004429117 | success |
| test (3.11.18) | 164004428718 | success |
| migration-integration | 164004429051 | success |
| docker | 164006692666 | success |

### 2.2 Evidence extracted from CI logs/artifacts

- `test (3.10)`: **1031 passed, 6 skipped, 4 warnings in 23.18 s**;
  `test (3.11.18)`: **1031 passed, 6 skipped, 39 warnings in 21.98 s**;
  `pip check` clean in both.
- `smoke-api (3.10)`: **33 passed, 2 skipped, 1 warning in 2.80 s**;
  `smoke-api (3.11.18)`: **33 passed, 2 skipped, 1 warning in 3.54 s**.
- `migration-integration`: `53 passed in 0.51s` (migration unit tests),
  `1 passed in 0.12s` (encoded `DATABASE_URL` credential integration),
  `17 passed in 2.11s` (plain PostgreSQL integration), `5 passed in 1.27s`
  (genuine TimescaleDB integration); service image pinned
  `timescale/timescaledb:2.32.3-pg16@sha256:753531ae...`.
- `sast`: Bandit high/high passed; detect-secrets reported
  `Secret scan clean (0 files with findings)` and uploaded `detect-secrets.json`
  with empty `results` (`artifact 18330744787`).
- `security (3.10)`: dependency audit gate passed (`No actionable dependency
  vulnerabilities`); 294 resolved deps, 96 blocked advisories (94 fixable only
  on Python >=3.11; 2 no-fix: `pillow` CVE-2026-137940, `bleach`
  GHSA-g75f-g53v-794x); artifact `pip-audit-report-3.10` ID `18332361222`.
- `security (3.11.18)`: dependency audit gate passed; 291 resolved deps, 1
  blocked advisory (`pillow 13.0.0`, CVE-2026-137940, no patched release);
  artifact `pip-audit-report-3.11.18` ID `18332176241`.
- `docker`: all steps passed: build on
  `python:3.11.18-slim-trixie@sha256:460ebf...`, `/healthz` and `/readyz`
  responded, container `healthy`, non-root uid `10001`, no `gcc`,
  PostgreSQL/TimescaleDB backend selection and connectivity, outage
  fail-closed (`fail-closed: PostgreSQL unavailable, no SQLite fallback`,
  `/readyz` 503 + `/healthz` 200 + `unhealthy`), recovery (`/readyz` 200 and
  `container health recovered`), Trivy full audit and fixable gate,
  built-image package check (`installed distributions checked: 189`, `pip`
  absent, `setuptools` present, `lightgbm` absent), artifact upload, stack
  stop. Builder log: `/opt/venv/bin/pip check` ->
  `No broken requirements found.`
- Trivy full audit artifact `trivy-image-audit` ID `18332159055`
  (`trivy-image-full.txt`): report summary shows only `debian 13.8: 66` and
  all Python/node package targets 0; Debian table summary
  `Total: 66 (HIGH: 66, CRITICAL: 0)`; fixed-version column blank for all
  findings (statuses `affected`/`fix_deferred`); fixable gate passed.
- Earlier optional live market-data probe (2026-12-29, not part of CI):
  **3 passed in 12.60 s** (public unauthenticated Binance REST, Binance WS,
  Yahoo chart; connectivity only; no orders).

### 2.3 CI iteration history (honest record)

| Run | Commit | Outcome | Findings/fixes |
|:--|:--|:--|:--|
| `52740343989` | `3678c21` | failed (2/12 jobs) | `sast` 5 detect-secrets false positives (fixed `cb5c3ff`); `docker` fixable Trivy Python HIGH findings (fixed `cb5c3ff`, `cca8880`). |
| `52745686833` | `cb5c3ff` | failed (1/12 jobs) | 11 jobs succeeded; `docker` failed only on remaining system setuptools 70.3.0. Fixed in `cca8880`. |
| `52748828935` | `cca8880` | failed (1/12 jobs) | 11 jobs succeeded; `docker` fixable gate still saw pip-vendored setuptools metadata. Fixed in `8bbe2b0`. |
| `52819847738` | `8bbe2b0` | success (12/12 jobs) | Prior final verification on Python 3.11.15/bookworm: 1018 passed, 6 skipped; Debian OS 90 unfixed (88 HIGH, 2 CRITICAL). |
| `52970322759` | `09dd56a` | success (12/12 jobs) | Current final code/CI verification on Python 3.11.18/trixie: 1031 passed, 6 skipped; Python package findings 0; Debian OS 66 HIGH, 0 CRITICAL, unfixed. |

---

## 3. Local verification evidence

| Check | Command / scope | Result |
|:--|:--|:--|
| Full pytest | Python 3.10.7, CI-equivalent exclusions (excluding 3 CLI smoke scripts) | **1031 passed, 9 skipped, 8 warnings in 319.74 s**, exit 0 |
| Targeted final regression suite | `tests/unit/test_market_data_contract.py` (28), `test_data_feed_resilience.py` (37), `test_ws_streamer.py` (14), `test_ml_validation_framework.py` (33), `tests/test_requirements_parse.py` (24), `tests/test_repository_hygiene.py` (9) | **145 passed in 12.16 s** |
| B2/B3 unit tests | `tests/unit/test_database_readiness_and_config.py` | **29 passed** |
| B5 mocked contract + WS + resilience tests | `test_market_data_contract.py` (28), `test_ws_streamer.py` (14), `test_data_feed_resilience.py` (37) | **79 passed** within targeted suite |
| B6 framework tests | `tests/unit/test_ml_validation_framework.py` | **33 passed** |
| Lint | `ruff check .` | clean |
| Compile | `compileall`/`py_compile` targeted files | exit 0 |
| Types | mypy incremental gate | success |
| Bandit | CI high/high and local high-severity gate | clean; unfiltered local targeted scan retains only pre-existing Low B311/B110 in `data_collector.py`, no High/Medium |
| Secret scan | detect-secrets on manifest+CSV locally; full CI scan | local targeted **0 findings**; CI **0 files with findings**; earlier full-repo local scan hung and was terminated (CI authoritative) |
| Requirements test | `tests/test_requirements_parse.py` (floor checks, unused heavy package removal) | 24 passed |
| YAML parse | PyYAML parse of `.github/workflows/ci.yml` and `docker-compose.yml` | passed |
| Diff hygiene | `git diff --check` | clean |
| Dependency audit (local supplemental) | Python 3.10.7 pip-audit via `scripts/audit_dependencies.py` | 0 actionable, blocked advisories reported (CI artifacts authoritative: 294 deps/96 blocked on 3.10; 291/1 on 3.11.18) |
| B6 real-history runner | `python scripts/run_ml_validation.py --csv validation_data/BTCUSDT_1h_2025.csv --provenance binance_public_archive ...` | exit 0; manifest hash match `true`; metrics below |
| B6 earlier synthetic fixture | deterministic 400-row synthetic data | 264 OOS rows; accuracy 0.5076; precision 0.5038; recall 1.0000; F1 0.6701; Brier 0.2445; ECE 0.1546; calibrated false; `HOLD (uncalibrated_model)`; `profitability_claim: false` (mechanics only) |
| B6 earlier untracked CSV | 1000 clean rows 2025-11-06T22:00Z..2025-12-18T13:00Z, SMA 5/20 | fold returns -1.997%, -1.933%, -7.846%, -10.182%; mean -5.49%; `profitability_claim: false`; superseded by tracked dataset |

---

## 4. Security and dependency audit evidence

- **Bandit:** high/high clean in CI `sast` and local high-severity gate.
- **detect-secrets:** clean (CI `sast`, artifact `18330744787`, empty
  `results`; local manifest/CSV targeted scan 0 findings).
- **pip-audit (CI artifacts):**
  - Python 3.10: 294 resolved dependencies; **0 actionable**, 96 blocked
    (94 patched releases require Python >=3.11; 2 no patched release:
    `pillow` CVE-2026-137940, `bleach` GHSA-g75f-g53v-794x).
  - Python 3.11.18: 291 resolved dependencies; **0 actionable**, 1 blocked
    (`pillow 13.0.0`, CVE-2026-137940, no patched release published).
  - Python 3.10 package counts: filelock 44, pillow 43, tornado 4, soupsieve 3,
    transformers 1, bleach 1.
- **Trivy built image (`v0.77.0`, HIGH/CRITICAL):**
  - Python packages: 5 HIGH at `3678c21` -> 1 HIGH at `cb5c3ff` -> 1 HIGH at
    `cca8880` -> **0 HIGH/CRITICAL** at `8bbe2b0` and `09dd56a`; fixed findings
    were `jaraco.context 5.3.0` (CVE-2026-23949 -> 6.1.0), `setuptools 70.3.0`
    (CVE-2025-47273 -> 78.1.1), `wheel 0.45.1` (CVE-2026-24049 -> 0.46.2).
  - Debian 12.15 OS at `8bbe2b0`: 90 unfixed (88 HIGH, 2 CRITICAL).
  - Debian 13.8 OS at `09dd56a`: **66 unfixed findings (66 HIGH, 0 CRITICAL)**,
    no fixed version listed at scan time; visible in `trivy-image-audit`
    artifact `18332159055`, not suppressed; fixable gate passed.
- **Python support/security-refresh policy:** added as a proposal to
  `SECURITY.md` (recorded 2026-12-31; recommended production interpreter
  3.11.18; 3.10 compatibility floor with blocked advisories; monthly/7-day
  refresh; no automatic risk acceptance). **Not yet approved by maintainers.**
- No credentials/secrets exposed in logs, HTTP responses, or committed files;
  error responses sanitized; secret-scan false positives replaced with safe
  placeholders; manifest checksums grouped scanner-safely.

---

## 5. Market-data reliability evidence (B5)

- Production code hardening (`ws_streamer.py`, `data_collector.py`):
  - A successful WebSocket handshake reports `DEGRADED
    connected_awaiting_data` and reaches `LIVE` only after a valid fresh kline
    is accepted; connect-and-close never reports `LIVE`.
  - `_ws` cleared in `finally` when socket exits/errors so `is_connected` is
    false during reconnect backoff and REST fallback is not suppressed.
  - Malformed JSON/Unicode frames count toward `malformed_messages` (threshold
    3 -> `DEGRADED`) and reset on a valid candle.
  - Reconnect backoff restarts at base delay after a healthy session; capped
    exponential backoff preserved for prolonged failures (`1, 2, 4, 8, 16, 32,
    60, 60` seconds tested).
  - Yahoo circuit-open check occurs before waiting on/consuming rate-limit
    tokens; token release on retry/error preserved.
- Deterministic mocked tests: `test_market_data_contract.py` **28 tests**,
  `test_ws_streamer.py` **14 tests**, `test_data_feed_resilience.py` **37
  tests** (includes status callback expectation `DEGRADED
  (connected_awaiting_data)` then `DISCONNECTED (stopped)`, never `LIVE`).
- Existing fail-closed behavior retained: kline validation rejects stale
  (`age > interval * 2`), future (`> 60 s` skew), malformed, NaN, negative,
  zero/negative price, negative volume, `high < low`, invalid timestamps,
  insufficient/gapped candles; signal integrity gate returns `HOLD`; REST 429
  retry/backoff and fallback status (`DEGRADED`/`STALE`) tested; Yahoo delayed
  fallback remains non-live.
- Earlier optional unauthenticated live connectivity probe (2026-12-29, local):
  **3 passed in 12.60 s** (Binance REST, Binance WS, Yahoo chart); not rerun
  this pass; connectivity only, not production reliability/SLA evidence; no
  credentials or orders used.

---

## 6. Real-history ML validation evidence (B6)

- **Dataset:** tracked `validation_data/BTCUSDT_1h_2025.csv` (8760 rows,
  2025-01-01T00:00Z..2025-12-31T23:00Z, hourly UTC); canonical SHA-256
  `1abf09c9dd74675569de7cb5bd0f20fed4d42fd6c256fc33c4cdc59071e5a487`; manifest
  verifies 12 Binance public monthly archives' publisher `.CHECKSUM` SHA-256
  digests; runner manifest hash match `true`; dataset quality: 0 duplicate,
  0 invalid, median/max gap 3600 s.
- **Setup:** standardized logistic regression, 6 trailing leak-free features,
  1-bar horizon, 4 expanding chronological folds (fit -> calibration -> test),
  Platt scaling fit on calibration slice only, threshold 0.5; feature dataset
  8688 rows (72 warm-up/missing dropped), label positive rate 0.50345.
- **OOS classification/calibration (n=5792):** accuracy **0.51899**
  (majority baseline 0.50432), precision **0.52167**, recall **0.55632**,
  F1 **0.53844**, Brier **0.24982**, Brier skill **0.00066**, ECE **0.00423**;
  confusion TP/FP/FN/TN = 1625/1490/1296/1381; accuracy 95% Wilson CI
  0.50612-0.53184; bootstrap accuracy CI 0.50612-0.53203; Brier bootstrap CI
  0.24917-0.25047. Calibration gate `accepted: true` only for probability
  calibration (ECE <= 0.05, 4 folds, n >= 200), with warning of marginal/no
  Brier skill; not evidence of edge/profitability.
- **Per-fold OOS:** fold 0 n=1448 acc 0.51865; fold 1 n=1448 acc 0.52348;
  fold 2 n=1448 acc 0.52210; fold 3 n=1448 acc 0.51174; folds are chronological
  with non-overlapping fit/calibration/test slices.
- **Regimes (OOS, calibrated):** SIDEWAYS n=433 acc 0.55427 F1 0.56036 Brier
  0.24878 ECE 0.03884; TRENDING_DOWN n=1163 acc 0.51763 F1 0.56274 Brier
  0.24947 ECE 0.01212; TRENDING_UP n=1185 acc 0.52489 F1 0.42138 Brier 0.24905
  ECE 0.01189; VOLATILE n=3011 acc 0.51210 F1 0.56031 Brier 0.25040 skill
  -0.00181 ECE 0.00926.
- **Uncertainty:** mean predicted probability 0.50245, std 0.02559; 99.189%
  within 0.1 of threshold; mean binary entropy 0.69182.
- **Fail-closed policy:** uncalibrated -> `HOLD (uncalibrated_model)`;
  calibrated research output with no approved model version -> `HOLD
  (invalid_model_version)`; production model version remains 0 (none
  approved); `PAPER_SIGNAL` only if calibrated and version > 0.
- **Cost-aware OOS backtest (research only):** SMA(5,20), 50% sizing, capital
  100,000, commission 0.1%, base slippage 5 bps, impact 10, max 50 bps,
  1-bar execution delay; 460 trades across 4 folds; fold returns -34.56%,
  -32.88%, -31.93%, -52.28%; mean **-37.91%**; `profitability_claim: false`.
- **Limitations:** single symbol/year, simple baseline, no multi-asset/multi-year
  or live fill/slippage evidence, no approved production model, Brier skill
  effectively zero; no profitability claim.

---

## 7. Files changed in this release-hardening pass

Code/data commit `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` (14 files):

- `.github/workflows/ci.yml`
- `Dockerfile`
- `SECURITY.md`
- `data_collector.py`
- `ml_validation.py`
- `requirements.txt`
- `scripts/fetch_validation_history.py` (new)
- `scripts/run_ml_validation.py`
- `tests/unit/test_data_feed_resilience.py`
- `tests/unit/test_market_data_contract.py`
- `tests/unit/test_ml_validation_framework.py`
- `ws_streamer.py`
- `validation_data/BTCUSDT_1h_2025.csv` (new)
- `validation_data/BTCUSDT_1h_2025.manifest.json` (new)

Documentation updated in this docs-only commit (7 files):

- `SECURITY_REMEDIATION_REPORT.md`
- `UPDATED_REMAINING_ISSUES.md`
- `V1_2_0_RELEASE_BLOCKER_REPORT.md`
- `V1_2_0_FINAL_RELEASE_DECISION.md`
- `FINAL_VERIFICATION_REPORT.md`
- `MARKET_DATA_RELIABILITY_REPORT.md`
- `ML_VALIDATION_REPORT.md`

Earlier release-hardening files from commits `3678c21`..`8bbe2b0` remain part
of the branch (see prior documentation commits), including B1/B2/B3/B7 runtime,
container, migration, and security test changes. No changes to `main`, no
tag/release/deployment, no real-money trading enablement, no test deletions, no
advisory suppression.

---

## 8. Branch/PR state checks

- Local and remote `v1.2.0-deps-ci-hardening` matched at `09dd56a` before the
  final docs-only commit; final docs commit pushed to same branch only.
- `main` and `origin/main` remain `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`.
- PR #21 remains open, draft, unmerged (API checked: state `open`, draft `true`,
  merged `false`, head branch `v1.2.0-deps-ci-hardening`, base `main`); not
  marked ready.
- No `v1.2.0` tag/release/GitHub deployment created.

---

## 9. Final verdict

**NOT READY FOR RELEASE.** B1, B2, B3, and B7 are resolved with regression tests
and remote CI evidence. B4, B5, and B6 have implemented controls, passing tests,
and improved evidence, but retain unresolved risks/missing production evidence:

1. **B4:** 66 unfixed Debian 13.8 OS HIGH findings (0 CRITICAL, reduced from
   90 including 2 CRITICAL), plus 1 no-fix pillow advisory on Python 3.11.18
   and 96 blocked advisories on Python 3.10. Proposed Python
   support/security-refresh policy in `SECURITY.md` awaits maintainer approval;
   documented maintainer risk acceptance is absent.
2. **B5:** deterministic mocked reliability coverage was expanded, but
   production market-data reliability is not proven (no soak/latency/SLA or real
   prolonged disconnect/rate-limit drills); earlier single optional live
   connectivity probe is connectivity-only.
3. **B6:** reproducible real-history evaluation was delivered, but OOS skill is
   marginal/no Brier skill (0.00066), single symbol/year, no approved
   production model/version or calibration sign-off, and cost-aware OOS SMA
   backtest is negative (mean -37.91%); no profitability claim is made and
   uncalibrated/unversioned outputs remain `HOLD`.

Passing CI is necessary but not sufficient for release. No merge, tag, release,
deployment, or live trading is authorized.
