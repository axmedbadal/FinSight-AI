# Test Verification Report - v1.2.0 Engineering Branch

> **Status updated (2026-12-27):** This is the 2026-12-19 local snapshot. Later hardening commits `40df9f2`, `19e7570` and `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` on `b20d209` completed **success** across all 11 jobs (lint, typecheck, compile, SAST, security/smoke-api/test on 3.10 and 3.11.15, and Docker build/compose/health/backend assertion/teardown). Release verdict remains **NOT READY FOR RELEASE**; current blockers and evidence are in `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`, `DOCKER_TIMESCALEDB_VERIFICATION.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (7 code commits `ec6c4a1..87a7829`; `main`
remains `3858115`; not pushed, no remote CI, no release)
**Local environment:** Python 3.10.7, Windows, SQLite-backed local tests (no
local Docker, no local PostgreSQL/TimescaleDB, no Python 3.11 interpreter).

---

## 1. Status summary

| Category | Result |
|:--|:--|
| Completed + verified locally | Full pytest suite, targeted marker/auth tests, ruff, py_compile/compileall, import smoke, incremental strict mypy, Bandit high/high, detect-secrets gate, dependency audit on 3.10, CI YAML parse |
| Implemented - not verified locally | Python 3.11 dependency resolution/audit, Docker compose runtime smoke, remote GitHub Actions jobs, PostgreSQL/TimescaleDB E2E, live exchange feeds, production ML calibration/retraining, PERF-1 timing benchmark |
| Not run / unavailable | Docker CLI/runtime (DEP-1), local TimescaleDB (DEP-2), Python 3.11 runtime, remote CI logs, CLI smoke files (excluded, same as CI job) |
| Not claimed | Coverage percentage, profitability/accuracy, worst-case VaR/CVaR, production security certification |

---

## 2. Full test suite

### Command (same exclusions as CI `test` job)

```text
python -m pytest tests -q --timeout=180 \
  --ignore=tests/test_monitor_startup_smoke.py \
  --ignore=tests/test_other_modes_smoke.py \
  --ignore=tests/test_trade_mode_smoke.py \
  -p no:cacheprovider
```

### Results

| Run | Result |
|:--|:--|
| Baseline on untouched `3858115` (prior measurement, same exclusions) | **759 passed, 4 skipped, 59 warnings in 365.82 s** |
| Final v1.2.0 working tree (after dependency/CI/healthz edits, before commits; code unchanged by commits) | **870 passed, 8 warnings in 382.43 s (0:06:22)**, exit 0 |
| Earlier intermediate v1.2.0 run reported in area reports | 865 passed, 8 warnings in 248.99 s (historical; superseded by 870-pass run above) |

The three excluded CLI smoke files spawn subprocesses and may touch the
network; this matches the existing CI test-job exclusions and is stated as a
limitation, not hidden. The final run includes the new `/healthz` regression
test, marker-aware requirements tests, council/gate, data feed, risk, ML,
backtest, monitoring, security and E2E tests.

### Targeted runs

| Scope | Command / selection | Result |
|:--|:--|:--|
| Latest targeted re-run after final edits | `pytest tests/test_requirements_parse.py tests/unit/test_monitoring_auth.py -q --timeout=120 -p no:cacheprovider` | **30 passed in 16.90 s** |
| Dashboard/API/compliance browser subset (prior in this worktree; includes real Chromium/Playwright) | `test_dashboard_compliance.py`, `test_monitoring_api_endpoints.py`, `tests/browser/test_dashboard_browser.py` | **106 passed** |
| Signal gate + meta-labeler + security subset (prior) | `test_signal_integrity_gate.py`, `test_meta_labeler_features.py`, `test_security_hardening.py` | **53 passed** |
| Paper accounting + DB recovery + E2E pipeline (prior) | `test_paper_accounting.py`, `test_db_recovery.py`, `tests/integration/test_complete_trading_pipeline.py` | **27 passed** |
| ML uncertainty (prior, included in final full run) | `tests/unit/test_ml_uncertainty.py` | **17 passed** |
| Backtest integrity (prior, included in final full run) | `tests/unit/test_backtest_integrity.py` | **10 passed** |
| Monitoring batch/auth/schema/runtime/API subset (prior) | batch writes, auth, schema, runtime fixes, API endpoints | **55 passed** |
| Security hardening (prior) | `tests/unit/test_security_hardening.py` | **13 passed** |

---

## 3. Static, build and security checks

| Check | Command | Result |
|:--|:--|:--|
| Ruff | `ruff check .` | `All checks passed!` (exit 0) |
| Main syntax | `python -m py_compile main.py` | exit 0 |
| Package compile | `python -m compileall -q finsight_ai monitoring_system scripts` | exit 0 |
| Import smoke | `python scripts/import_smoke.py` | `Import smoke OK: 20 core modules imported.` (exit 0) |
| Incremental strict mypy | `python -m mypy --config-file mypy.ini monitoring_system/rate_limiter.py signal_integrity_gate.py meta_labeler.py` | `Success: no issues found in 3 source files` (exit 0) |
| Bandit high severity/high confidence | `python -m bandit -r . -lll -iii -x "./.git,./tests,./venv,./.venv,./output,./data,./logs,./models" -q` | exit 0, 0 findings at high/high |
| Broader Bandit medium scan | `python -m bandit -r . -ll -ii -x ... -q` | exit 1 informational (not CI gate); totals: high 0, medium 60, low 210 |
| Secret scan | detect-secrets over 321 tracked/new project files + `python scripts/check_secrets_scan.py <report>` | Clean: 0 files with findings, check exit 0 |
| Dependency audit | `python scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt --json <temp>` | exit 0; 277 resolved dependencies, 0 actionable, 93 Python-3.10-blocked advisories |
| CI workflow YAML parse | `yaml.safe_load('.github/workflows/ci.yml')` | Parsed; 8 jobs: `lint, typecheck, compile, test, smoke-api, security, sast, docker`; docker has 4 steps |

Dependency audit breakdown (Python 3.10.7):

```text
filelock 4.1.0    44 advisories   (patched releases require Python >=3.11)
pillow 12.3.0     42 advisories   (patched releases require Python >=3.11)
soupsieve 2.10     3 advisories   (patched releases require Python >=3.11.5)
tornado 6.5.10     4 advisories   (patched releases require Python >=3.11)
Total: 93 non-actionable advisories; 0 actionable fixes.
```

Ruff note: invoking `ruff check requirements.txt` directly fails because Ruff
parses it as Python; normal `ruff check .` excludes requirements files and is
the repository gate.

Mypy caveat: QA-1 is an **incremental** gate for three clean modules only.
Repository-wide strict mypy still has legacy typing debt; no claim is made
that the entire codebase is mypy-clean.

---

## 4. Tests/features added or expanded in v1.2.0

- `tests/unit/test_live_council_v2_integration.py` - default v2 council path,
  fail-closed behavior, gate rejection, legacy opt-out, stale/gapped data.
- `tests/unit/test_signal_integrity_gate.py` - regression for missing-attribute
  `SignalValidation` construction bug.
- `tests/unit/test_data_feed_resilience.py` - WS lifecycle/status, rolling CSV,
  REST fallback/health transitions, candle integrity rejection paths, removal
  of stale feature fallback.
- `tests/unit/test_risk_gate.py` - concentration/correlation limits, breaker
  fail-closed, close-path exemption and PnL state.
- `tests/unit/test_ml_uncertainty.py` - Gaussian NLL/uncertainty updates,
  chronological guard, metrics, calibration split.
- `tests/unit/test_backtest_integrity.py` (expanded) - CVaR, baseline,
  execution assumptions and preserved look-ahead tests.
- `tests/unit/test_monitoring_batch_writes.py` - grouped `executemany`,
  ordering, fallback and persistence.
- `tests/unit/test_security_hardening.py` - Socket.IO auth/rate limiter/
  broadcast cases.
- `tests/unit/test_monitoring_auth.py` - adds `/healthz` unauthenticated
  minimal response test.
- `tests/test_requirements_parse.py` - marker-aware parsing/duplicate checks
  for Python 3.10.7, 3.11.9, 3.12.9 and explicit pandas/NumPy version
  selection assertions.
- `tests/unit/test_paper_accounting.py` - stop-loss close net-realized PnL and
  pnl_percent regression.
- Existing E2E pipeline, paper accounting, DB recovery and dashboard tests
  continue to pass.

---

## 5. Not verified / explicit limits

1. **Remote CI** on the 7 code commits has not run; local equivalents are not a
   substitute for GitHub Actions on the pushed commit.
2. **Python 3.11** is not installed locally (`py -0p` only 3.10); the marker
   tests are parsing/evaluation tests, not an actual 3.11 pip resolve/import
   or `pip-audit` run. CI `security` matrix covers 3.10 and 3.11, not yet run.
3. **Docker build/runtime** (`docker compose build`, `compose up`, `/healthz`
   probe) was not run locally: no `docker` command. Added to CI `docker` job but
   not executed remotely.
4. **PostgreSQL/TimescaleDB** runtime was not available locally; local tests
   use SQLite. CI `test` job configures TimescaleDB but has not run for these
   commits.
5. **Live exchange/network feeds** and real historical data were not exercised;
   feed tests use deterministic mocks/fixtures. Yahoo remains delayed fallback.
6. **ML training/calibration** tests verify mechanics on synthetic fixtures;
   no production model training, calibration curve, OOS accuracy or
   profitability study was run.
7. **Performance**: PERF-1 batching correctness is tested, but no controlled
   before/after timing benchmark was measured; PERF-2 was not re-benchmarked.
8. **CLI smoke tests** excluded from the full run (same as CI); no claim that
   they pass in all network environments.
9. **No coverage percentage** is claimed.

All commands/results above are actual local observations from this worktree;
nothing was fabricated or extrapolated to remote environments.
