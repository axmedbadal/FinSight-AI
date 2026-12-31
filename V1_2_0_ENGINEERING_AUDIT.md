# v1.2.0 Engineering Audit

> **Status updated (2026-12-27):** This is the 2026-12-19 local snapshot. Later hardening commits `40df9f2`, `19e7570` and `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` on `b20d209` completed **success** across all 11 jobs (lint, typecheck, compile, SAST, security/smoke-api/test on 3.10 and 3.11.15, and Docker build/compose/health/backend assertion/teardown). Release verdict remains **NOT READY FOR RELEASE**; current blockers and evidence are in `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`, `DOCKER_TIMESCALEDB_VERIFICATION.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (base `3858115`; `main` unchanged)
**Status:** Engineering commits created locally on the branch; not pushed, no
PR, no merge, no tag, no release, no remote CI run.

---

## 1. Commit map

| Commit | Message | Files |
|:--|:--|:--|
| `ec6c4a1` | `chore(deps): gate pandas and numpy upgrades by Python version` | `requirements.txt`, `tests/test_requirements_parse.py` |
| `7bee834` | `feat(runtime): wire 15-agent council gate and resilient market data` | `main.py`, `council_v2.py`, `signal_generator.py`, `signal_integrity_gate.py`, `data_collector.py`, `ws_streamer.py`, `tests/unit/test_live_council_v2_integration.py`, `tests/unit/test_signal_integrity_gate.py`, `tests/unit/test_data_feed_resilience.py` |
| `a1d45a7` | `feat(risk): enforce portfolio limits and fix paper close accounting` | `risk_manager.py`, `order_executor.py`, `monitoring_system/execution_engine.py`, `API.md`, `tests/unit/test_risk_gate.py`, `tests/unit/test_paper_accounting.py` |
| `35469a0` | `feat(ml): train uncertainty heads and enforce chronological calibration` | `ml_trainer.py`, `heterogeneous_ensemble.py`, `meta_labeler.py`, `tests/unit/test_ml_uncertainty.py` |
| `e1ccfa9` | `feat(backtest): add CVaR, baseline and execution-assumption reporting` | `backtester.py`, `BACKTESTING.md`, `tests/unit/test_backtest_integrity.py` |
| `d468d1c` | `feat(monitoring): batch metric writes and surface missing dashboard data` | `monitoring_system/monitoring_manager.py`, `monitoring_system/start_monitoring.py`, `monitoring_system/dashboard.html`, `tests/unit/test_monitoring_batch_writes.py` |
| `87a7829` | `feat(security): harden dashboard auth and expand CI quality gates` | `.github/workflows/ci.yml`, `Dockerfile`, `DEPLOYMENT.md`, `requirements-dev.txt`, `monitoring_system/monitoring_api.py`, `monitoring_system/rate_limiter.py`, `scripts/check_secrets_scan.py`, `tests/unit/test_monitoring_auth.py`, `tests/unit/test_security_hardening.py`, `mypy.ini`, `api_integration_validation.py`, `error_handling/recovery/data_recovery.py`, `news_analyzer.py`, `report_writer.py` |

The required reports, README refresh and documentation synchronization are in
the final documentation commit. `main` remains at `3858115`.

---

## 2. Phase 1 - PR #20 dependency review and CI

### 2.1 PR #20 facts

- PR #20: Dependabot group update (`ci: bump the python-dependencies group
  with 52 updates`), head `722c2e847bb8c22e24cca0fdd49acba7d73d9d0f`, base
  `3858115`; changed files: `requirements.txt`, `requirements-dev.txt`.
- Remote check conclusions available from the public API: `lint` success,
  `compile` success, `security (3.11)` success, `docker` skipped,
  `security (3.10)` failure, `test` failure, `smoke-api` failure. Job logs
  require authentication (API 403), so failure diagnosis is by metadata and
  configuration: the PR raises package floors to releases requiring Python
  >=3.11, which cannot install/test on the 3.10 job.
- **Decision: do not merge PR #20 as-is.** It breaks the documented Python
  3.10 compatibility floor and bundles 52 dependency bumps, many of which have
  not been validated against the test suite on 3.11+.

All 52 PR #20 package updates were reviewed against PyPI release metadata
(`Requires-Python` at the PR lower bound and latest release):

- **14 updates are blocked on Python 3.10** (target lower bound requires
  >=3.11; `soupsieve` requires >=3.11.5).
- **38 updates are metadata-compatible with Python 3.10** at the PR target
  lower bound. They were left at the repository's existing ranges/caps rather
  than merging unverified major upgrades. (`tokenizers` and `xgboost` have
  newest releases requiring 3.11/3.12, but their PR lower bounds support 3.10;
  pip resolves the newest compatible release.)
- **Only pandas and NumPy received new conditional ranges:** Python 3.10 keeps
  the existing compatible generation; Python 3.11+ selects the reviewed PR
  targets. This directly addresses the original incompatibility while
  preserving 3.10.

### 2.2 Full 52-package review

| Package | PR #20 target | Python support at target | Decision / disposition |
|:--|:--|:--|:--|
| accelerate | `>=1.16.0` | >=3.11.0 | Blocked on 3.10; not adopted |
| black | `>=26.12.0` | >=3.11 | Blocked on 3.10; dev bump not adopted |
| filelock | `>=4.5.3,<5.0.0` | >=3.11 | Blocked on 3.10; existing 3.11+ marker/patched floor retained |
| matplotlib | `>=3.11.2,<4.0.0` | >=3.11 | Blocked on 3.10; not adopted |
| numpy | `>=2.4.6,<2.5.0` | >=3.11 | Conditional marker added: 3.10 keeps `<2.4`; 3.11+ uses reviewed `>=2.4.6,<2.5.0` |
| pandas | `>=3.1.2,<4.0.0` | >=3.11 | Conditional marker added: 3.10 keeps `<3.0`; 3.11+ uses reviewed `>=3.1.2,<4.0.0` |
| pre-commit | `>=4.7.0` | >=3.11 | Blocked on 3.10; dev bump not adopted |
| scikit-learn | `>=1.9.1,<2.0.0` | >=3.11 | Blocked on 3.10; not adopted |
| scipy | `>=1.17.1` | >=3.11 | Blocked on 3.10; not adopted |
| shap | `>=0.51.0` | >=3.11 | Blocked on 3.10; not adopted |
| soupsieve | `>=4.1.5,<5.0.0` | >=3.11.5 | Blocked on 3.10; existing 3.11+ marker/patched floor retained |
| torch | `>=2.15.0,<3.0.0` | >=3.11 | Blocked on 3.10; existing security floor retained |
| transformers | `>=5.27.1,<6.0.0` | >=3.11.0 | Blocked on 3.10; existing security floor retained |
| websockets | `>=17.4,<18.0.0` | >=3.11 | Blocked on 3.10; existing `<12` cap retained |
| Flask-CORS | `>=6.0.5,<7.0.0` | <4,>=3.9 | Metadata-compatible; not bumped in this pass |
| Flask-SocketIO | `>=5.7.2,<6.0.0` | >=3.8 | Metadata-compatible; not bumped in this pass |
| aiofiles | `>=25.1.0` | >=3.9 | Metadata-compatible; not bumped in this pass |
| aiohttp | `>=3.14.5,<4.0.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| alpha-vantage | `>=3.0.0` | unspecified | Metadata-compatible; not bumped in this pass |
| asyncpg | `>=0.32.0` | >=3.9.0 | Metadata-compatible; not bumped in this pass |
| beautifulsoup4 | `>=4.15.0,<5.0.0` | >=3.7.0 | Metadata-compatible; not bumped in this pass |
| ccxt | `>=4.5.97,<5.0.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| datasets | `>=5.2.0` | >=3.10.0 | Metadata-compatible; not bumped in this pass |
| huggingface_hub | `>=2.7.0` | >=3.10.0 | Metadata-compatible; not bumped in this pass |
| ipywidgets | `>=8.1.9` | >=3.7 | Metadata-compatible; not bumped in this pass |
| jupyter | `>=1.1.1` | unspecified | Metadata-compatible; not bumped in this pass |
| lightgbm | `>=4.7.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| loguru | `>=0.8.0,<1.0.0` | >=3.5 | Metadata-compatible; not bumped in this pass |
| mapie | `>=1.6.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| mypy | `>=2.4.1` | >=3.10 | Metadata-compatible; not bumped in this pass |
| nltk | `>=3.10.4` | >=3.10 | Metadata-compatible; not bumped in this pass |
| pip-audit | `>=2.10.1` | >=3.10 | Metadata-compatible; not bumped in this pass |
| plotly | `>=7.2.0,<8.0.0` | >=3.10 | Metadata-compatible; existing `<6` cap retained pending upgrade validation |
| psycopg2-binary | `>=2.9.13,<3.0.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| pydantic | `>=2.14.4,<3.0.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| pytest | `>=9.2.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| pytest-asyncio | `>=1.5.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| pytest-cov | `>=7.1.0` | >=3.9 | Metadata-compatible; not bumped in this pass |
| pytest-timeout | `>=2.4.0` | >=3.7 | Metadata-compatible; not bumped in this pass |
| python-binance | `>=1.0.38` | unspecified | Metadata-compatible; not bumped in this pass |
| python-dotenv | `>=1.2.4,<2.0.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| requests | `>=2.34.2,<3.0.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| ruff | `>=0.17.7` | >=3.7 | Metadata-compatible; not bumped in this pass |
| selenium | `>=4.55.0,<5.0.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| spacy | `>=3.8.21` | <3.16,>=3.10 | Metadata-compatible; not bumped in this pass |
| statsmodels | `>=0.15.0,<0.16.0` | >=3.10 | Metadata-compatible; not bumped in this pass |
| ta | `>=0.11.0,<0.12.0` | unspecified | Metadata-compatible; not bumped in this pass |
| tenacity | `>=9.2.1` | >=3.10 | Metadata-compatible; not bumped in this pass |
| tokenizers | `>=0.23.3` | >=3.10 at lower bound (latest 1.0.0 needs >=3.11) | Metadata-compatible via pip resolution; not bumped in this pass |
| tqdm | `>=4.70.1,<5.0.0` | >=3.8 (latest >=3.10) | Metadata-compatible; not bumped in this pass |
| xgboost | `>=3.2.0` | >=3.10 at lower bound (latest 3.4.1 needs >=3.12) | Metadata-compatible via pip resolution; not bumped in this pass |
| yfinance | `>=1.8.0` | unspecified | Metadata-compatible; not bumped in this pass |

Note: `Flask-CORS` and `tqdm` have target/lower bounds supporting Python 3.10;
the table's support column records the published target metadata. In the
original 2026-12-19 audit the shared Python 3.10.7 environment retained its
pre-existing versions and was not recreated from the edited requirements. The
2026-12-21 hardening pass verified fresh `uv` environments from the edited
manifests: Python 3.11.15 resolved the latest allowed generation (including
`pandas 3.1.2`, `numpy 2.4.6`, `torch 2.16.0+cpu`, `transformers 5.27.1` and
`soupsieve 4.1.6`), while Python 3.10.20 resolved the Python-3.10-compatible
generation (`pandas 2.3.3`, `numpy 2.2.6`, `soupsieve 2.10`, etc.). Both clean
environments are recorded in `PYTHON_311_CI_VERIFICATION.md`.

### 2.3 PR #19 and CI workflow changes

- PR #19 (`actions/upload-artifact` v4 -> v7, head
  `dffc56b98ff8fa7487a76c4aa0157209708990c8`) had all remote checks successful;
  adopted in the `security` and `sast` upload steps.
- CI now has jobs: `lint`, `typecheck` (incremental strict mypy), `compile`,
  `test` (TimescaleDB service; Python 3.10 only in this audit snapshot),
  `smoke-api`, `security` (dependency audit on Python 3.10 and 3.11), `sast`
  (Bandit high/high plus detect-secrets script gate) and `docker`.
- `docker` now depends on `typecheck`, builds images, runs `docker compose up
  -d`, polls `http://localhost:5000/healthz` for up to 60 s, dumps logs on
  failure and always tears down with `docker compose down -v`.
- **Real bug found during CI audit:** after SEC-1 authentication hardening, the
  Dockerfile healthcheck called authenticated
  `/api/monitoring/components/status` without credentials or same-origin
  headers, so containers would become unhealthy (401). Added a minimal
  unauthenticated `GET /healthz` (`{"status":"ok"}`) outside `/api/` and
  `/admin/`, updated `Dockerfile` and `DEPLOYMENT.md`, and added
  `test_healthz_is_unauthenticated_and_minimal`.
- Local YAML parse succeeded with all 8 jobs. Remote CI has not run for these
  commits; the workflow is **implemented, not remotely verified**.

### 2.4 Phase 1 status

| Status | Items |
|:--|:--|
| Completed + verified | 52-package metadata review; PR #20 no-merge decision; marker-aware requirements tests; local dependency audit; PR #19 adoption decision; healthz bug fix + test; local YAML parse |
| Implemented - not fully verified | CI `typecheck`/`sast`/`docker` runtime smoke; Python 3.11 marker resolution; Python 3.11 dependency audit; upload-artifact v7 in this workflow |
| Partially implemented | None in Phase 1 scope |
| Not implemented / blocked | Remote GitHub Actions execution/log verification; unverified 38 dependency bumps intentionally not merged |

---

## 3. Phases 2-5 implementation audit

| Area | Status | Key facts / evidence |
|:--|:--|:--|
| 15-agent council live integration | Completed + verified (unit/integration fixtures) | Default live path uses `CouncilOrchestrator` + mandatory gate; fail-closed HOLD/confidence 0; explicit legacy opt-out; per-call `meta_prob`; calibrated/versioned meta-labeler required; fixed `SignalIntegrityGate.validate` missing-attribute construction bug with regression test. |
| Market data reliability | Completed + verified (unit fixtures); live connectivity unverified | Hard pre-signal candle gate (freshness, future, duplicates, ordering, gaps); stale feature cache fallback removed; WebSocket lifecycle wired with REST fallback and rolling CSV; feed health starts DEGRADED and is LIVE only on WS event. |
| Risk management | Completed + verified (unit/E2E); margin/short model not implemented | Sector/geographic/asset-class/correlation limits enforced pre-trade; close-path exemption and clamp preserved; optional fail-closed circuit breaker; mock risk approval removed from `main.py`; net realized PnL on all exit paths. |
| ML uncertainty/calibration | Completed + verified (mechanics); production model not implemented | Gaussian-NLL uncertainty loss; chronological OOS guard and metrics; calibrator Brier/ECE; chronological heterogeneous ensemble meta/calibration split; timezone warning fix. Untrained models remain rejected by gate. |
| Backtest integrity | Completed + verified | Next-bar-open default retained; CVaR 95/99, buy-and-hold baseline, execution-assumption metadata/comparison; legacy same-bar comparability caveat documented. |
| Monitoring/dashboard/performance | Partially implemented (correctness verified, benchmark absent) | Batched metric writes with grouped `executemany` and fallback; dashboard missing-data placeholders and non-finite equity filtering; auth-aware dashboard bootstrapping; PERF-1 no controlled timing benchmark; PERF-2 not re-benchmarked. |
| Security | Completed + verified locally; remote CI not verified | Socket.IO auth, HTTP rate limit, SAST/secret scan, fixed 5 high Bandit findings, dependency audit, healthz liveness; see `SECURITY_AUDIT.md`. |
| QA / typing | Partially implemented | Incremental strict mypy gate covers 3 clean modules; legacy typing debt remains outside gate. |

Detailed area evidence is in `ARCHITECTURE_INTEGRATION_REPORT.md`,
`MARKET_DATA_RELIABILITY_REPORT.md`, `RISK_MANAGEMENT_REPORT.md`,
`ML_VALIDATION_REPORT.md`, `BACKTEST_INTEGRITY_REPORT.md`,
`PERFORMANCE_REPORT.md` and `TEST_VERIFICATION_REPORT.md`.

---

## 4. Final local verification summary

| Check | Result |
|:--|:--|
| Full pytest (3 CLI smoke files excluded) | **870 passed, 8 warnings in 382.43 s (0:06:22)** |
| Targeted requirements marker + monitoring auth tests | **30 passed in 16.90 s** |
| `ruff check .` | All checks passed |
| `python -m py_compile main.py` / `compileall` | exit 0 / exit 0 |
| `scripts/import_smoke.py` | 20 core modules imported |
| Incremental strict mypy (3 modules) | Success: no issues |
| Bandit high-severity/high-confidence (`-lll -iii`) | exit 0, 0 high findings |
| Broader Bandit medium scan (`-ll -ii`) | exit 1 informational; 0 high, 60 medium, 210 low findings, not CI-gated |
| detect-secrets scan + script gate | Clean: 0 findings across 321 tracked/new files (documented exclusions) |
| Dependency audit after marker edits | exit 0; 277 resolved deps, 0 actionable, 93 Python-3.10-blocked advisories |
| CI YAML parse | succeeded; 8 jobs |
| Remote CI / Docker runtime / local TimescaleDB / Python 3.11 / live feeds / ML real-data validation | **Not run / unverified** (no local Docker, PostgreSQL, Python 3.11 or network integration in this environment) |

---

## 5. Outstanding work and readiness

**v1.2.0 is not release-ready yet.** The branch is ready for maintainer review
and (only with authorization) push to trigger remote CI. Required before any
release/tag/merge:

1. Review these 7 code commits and the documentation commit; confirm dependency
   decisions.
2. With authorization, push the branch and obtain green remote CI on Python
   3.10 and 3.11, including the TimescaleDB test service, dependency audit,
   SAST/secret scan and Docker compose runtime `/healthz` smoke.
3. Verify Docker runtime and PostgreSQL/TimescaleDB locally or in CI; verify
   Python 3.11 install/import/audit.
4. Decide whether the intentionally uncalibrated default ML behavior (HOLD) and
   unverified live feed/PERF-1 performance are acceptable for release notes;
   otherwise provision and independently validate a trained/calibrated model.
5. Complete maintainer-authorized PR review, merge, tag and release; do not
   modify `main` directly.

See `UPDATED_REMAINING_ISSUES.md` for the complete backlog.

---

## 6. Post-audit dependency/CI hardening (2026-12-21)

Follow-up branch: `v1.2.0-deps-ci-hardening` (created from
`v1.2.0-engineering` at `99db06b`; `origin/main` remains `3858115`).

- **SoupSieve marker corrected.** The 2026-12-19 reports described
  `soupsieve>=4.1.4,<5.0.0; python_version >= "3.11"` as installing patched
  floors on Python 3.11+. That was inaccurate: every SoupSieve 4.1.4+ release
  requires Python `>=3.11.5`. The marker is now
  `python_full_version >= "3.11.5"` (PEP 508 `python_version` is only `3.11`
  on 3.11.x, so the brief's literal `python_version >= "3.11.5"` target would
  be false on every Python 3.11 release).
- **Residual gap documented.** Python 3.11.0–3.11.4 cannot install patched
  SoupSieve; BeautifulSoup4 resolves SoupSieve 3.0.1 there, which predates the
  3.0.2 fixes. Python 3.10 remains on SoupSieve 2.10 with no installable fix.
- **CI test coverage expanded.** The `test` job now runs a Python
  `["3.10", "3.11.9"]` matrix with the same TimescaleDB service, dependency
  install, `pip check`, import smoke and test command. The `security` matrix
  uses the same `3.11.9` patch release.
- **PR #20 review completed.** 12 unmarked target floors require Python
  >=3.11 and break 3.10; 2 are marker-gated (`filelock`, `soupsieve`); 38 are
  metadata-compatible. PR #20 was not merged. Full 52-row assessment is in
  `DEPENDENCY_COMPATIBILITY_REPORT.md`.
- **Regression test added.** `tests/test_requirements_parse.py` now asserts the
  patched SoupSieve floor is selected only on Python 3.11.5+ and uses
  `python_full_version`.
- **Clean-environment verification completed (2026-12-21):**
  - Python 3.11.15 (`uv` venv, 275 packages): `pip check` -> `No broken
    requirements found.`; import smoke 20 modules; `py_compile` and
    `compileall` exit 0; Ruff `All checks passed!`; requirements regression
    tests `24 passed`; full pytest `867 passed, 1 skipped, 35 warnings in
    138.38s`; dependency audit exit 0, 273 resolved dependencies, 0
    advisories.
  - Python 3.10.20 (`uv` venv, 279 packages): `pip check` -> `No broken
    requirements found.`; import smoke 20 modules; `py_compile` and
    `compileall` exit 0; Ruff `All checks passed!`; requirements regression
    tests `24 passed`; full pytest `867 passed, 1 skipped, 4 warnings in
    175.96s`; dependency audit exit 0, 277 resolved dependencies, 0
    actionable, 96 blocked advisories (`filelock 44`, `pillow 43`,
    `soupsieve 3`, `tornado 4`, `transformers 1`, `lightgbm 1`).
  - The single skipped test on both interpreters is the optional Playwright
    browser module (`Playwright is not installed`).
- **Fresh-install compatibility fix:** `Flask-SocketIO 5.7.3` /
  `python-socketio 5.20.0` returns a disconnected test client from
  `socketio.test_client()` on rejected handshakes instead of raising
  `ConnectionRefusedError`. `tests/unit/test_security_hardening.py` now uses
  `_assert_socket_connect_rejected()` to accept both behaviors and assert the
  client is disconnected and `get_received()` raises; server-side
  authentication rejection is unchanged.
- **Not run / remaining blockers:** remote CI, Docker build/runtime `/healthz`
  smoke and local PostgreSQL/TimescaleDB E2E remain not run; release remains
  blocked until those pass on pushed commits and maintainer review completes.
- Verification results for the new branch are recorded in
  `PYTHON_311_CI_VERIFICATION.md`. Remote CI and Docker runtime remain not run.
