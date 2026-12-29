# Final Verification Report — v1.2.0

> **Reconciled status (2026-12-29):** The original 2026-12-19 local snapshot is retained below as historical evidence. Current branch `v1.2.0-deps-ci-hardening` is pushed to `origin/v1.2.0-deps-ci-hardening`; audit baseline HEAD `be4070af21a8f9f208a168db55ff0c7b5cbe005e`; migration evidence code commit `b43f4a20ab74886539f38e98e17e6c007baa75fd`; draft PR #21 is open against `main` (`main` and `origin/main` remain `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`, untouched, PR not merged); no `v1.2.0` tag/release exists; latest published release remains `v1.1.0`.
>
> **Remote CI (authoritative):** run `52504778296` on `b43f4a2` (`pull_request`, completed `2026-12-29T11:04:45Z`) is **success across 12/12 jobs**: `lint`, `typecheck`, `compile`, `sast`, `security (3.10)`, `security (3.11.15)`, `smoke-api (3.10)`, `smoke-api (3.11.15)`, `test (3.10)`, `test (3.11.15)`, `migration-integration` (`162435482118`), and `docker` (`162438209437`).
>
> **Migration/TimescaleDB:** SQLite→PostgreSQL/TimescaleDB migration is complete and verified — 53 unit tests, 17 plain PostgreSQL integration tests (local temp PostgreSQL 12.2), **5 genuine TimescaleDB integration tests (remote CI only)**, 6 genuine hypertables verified (remote CI only), 19,769/19,769 real-source rows migrated and verified, idempotent rerun inserted 0 duplicates. See `DATABASE_MIGRATION_VERIFICATION_REPORT.md`. Honest limitation: genuine TimescaleDB was verified **remotely in CI, not locally** (local machine has plain PostgreSQL 12.2 only, no Docker/TimescaleDB extension).
>
> **Release verdict:** **NOT READY FOR RELEASE.** `ROADMAP.md` is clean and matches `main` (B8 resolved). Open blockers **B1–B7** remain: Docker `HEALTHCHECK` runtime status and built-image audit (B1); readiness vs liveness and silent SQLite fallback (B2); compose password URL encoding (B3); residual dependency advisories — 2 no-fix on Python 3.11.15, 96 blocked on 3.10.20 (B4); live exchange feed verification (B5); production ML calibration/real-history validation (B6); non-root container runtime and image pinning (B7). Current authoritative documents: `V1_2_0_FINAL_RELEASE_DECISION.md`, `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `DATABASE_MIGRATION_VERIFICATION_REPORT.md`, `DOCKER_TIMESCALEDB_VERIFICATION.md`, `UPDATED_REMAINING_ISSUES.md`.

---

## Historical 2026-12-19 local snapshot

**Date:** 2026-12-19
**Branch at snapshot:** `v1.2.0-engineering` (base `3858115`; `main` untouched)
**Status at snapshot:** Committed locally in 7 code commits (`ec6c4a1`, `7bee834`,
`a1d45a7`, `35469a0`, `e1ccfa9`, `d468d1c`, `87a7829`) plus the documentation
commit; at that time not pushed, no PR/merge/tag/release, no remote CI run.
Those gaps are resolved on the current branch as described above.

### 1. Scope verified locally at snapshot

All v1.2.0 gap items and the PR #20 dependency/CI audit were checked locally:
ARCH-1, DATA-1/2/3, SIG-1, RISK-1/2, ML-1, QA-1 (incremental), QA-2, QA-3,
UI-1/2, SEC-1/2/3, PERF-1, DOC-1/2, plus Docker healthcheck fix (`/healthz`),
CI `typecheck`/`sast`/Docker runtime smoke and upload-artifact v7.

### 2. Historical local test results (2026-12-19)

| Check | Result |
|:--|:--|
| Baseline on `3858115` (same exclusions, prior measurement) | 759 passed, 4 skipped, 59 warnings in 365.82 s |
| Final full suite (3 CLI smoke files excluded, matching CI) | **870 passed, 8 warnings in 382.43 s (0:06:22)** |
| Latest targeted requirements marker + monitoring auth run | **30 passed in 16.90 s** |
| Earlier targeted subsets in this worktree | Dashboard/API/browser 106; signal/security 53; accounting/DB/E2E 27; ML 17; backtest 10; monitoring 55 |
| Ruff (`ruff check .`) | All checks passed |
| `py_compile main.py`, `compileall` | exit 0 / exit 0 |
| `scripts/import_smoke.py` | Import smoke OK: 20 core modules imported |
| Incremental strict mypy (3 modules) | Success: no issues found in 3 source files |
| Bandit high/high (`-lll -iii`) | exit 0, 0 high findings (broader `-ll -ii`: 60 medium, 210 low) |
| detect-secrets + `scripts/check_secrets_scan.py` | Clean: 0 findings across 321 tracked/new project files |
| Dependency audit after requirements marker edits | exit 0; 277 resolved deps, 0 actionable, 93 Python-3.10-blocked advisories |
| CI YAML parse | succeeded; 8 jobs at that snapshot |

Full command used at snapshot:

```text
python -m pytest tests -q --timeout=180 \
  --ignore=tests/test_monitor_startup_smoke.py \
  --ignore=tests/test_other_modes_smoke.py \
  --ignore=tests/test_trade_mode_smoke.py \
  -p no:cacheprovider
```

Mypy caveat: QA-1 gates only the three clean modules above; legacy typing debt
outside them remains. Mypy review also exposed and fixed the
`SignalValidation` missing-attribute construction bug in the gate.

### 3. Historical limits at snapshot (now superseded where noted)

- Remote CI had not yet run for those commits at that snapshot; **now verified** in run `52504778296` (12/12 jobs).
- Docker runtime was not run locally at that snapshot; **now verified in remote CI** (build/compose/`/healthz`/backend assertion/teardown). Local Docker remains unavailable, and Dockerfile `HEALTHCHECK` status plus built-image audit remain **open (B1)**.
- PostgreSQL/TimescaleDB E2E was not run locally at that snapshot (SQLite tests only); **now plain PostgreSQL 12.2 verified locally and genuine TimescaleDB verified remotely in CI only**. Local TimescaleDB remains unavailable.
- Python 3.11 was not installed at that snapshot; **now verified locally in a clean 3.11.15 venv** (868 passed, 1 skipped; requirements 25 passed; audit 2 no-fix advisories) and in CI.
- Live exchange/network feeds were not exercised; **still not exercised (open B5)** — deterministic/mocked fixtures only.
- No production-trained/calibrated ML model or real-data validation study existed; **still not performed (open B6)** — untrained/uncalibrated predictions fail closed to `HOLD`.
- PERF-1 correctness tested, but no controlled timing benchmark measured; **still outstanding**.
- No coverage percentage, profitability or accuracy claim is made. Passing CI does not prove trading profitability or live-trading readiness.

### 4. Current evidence summary (2026-12-29)

| Check | Result | Scope |
|:--|:--|:--|
| Migration unit tests | **53 passed** | Local Python 3.10.7 |
| Plain PostgreSQL integration | **17 passed** (371.40 s) | Local temp PostgreSQL 12.2 |
| Genuine TimescaleDB integration | **5 passed** | Remote CI run `52504778296` |
| Full local pytest (CI exclusions) | **942 passed, 5 skipped, 8 warnings** (505.07 s), exit 0 | Local Python 3.10.7 |
| Real-source rehearsal (`data/monitoring.db`) | **15/15 tables, 19,769/19,769 rows**, SHA-256 digests matched | Local temp PostgreSQL 12.2 |
| Idempotent rerun | **0 inserted**, 19,769 already present, no duplicates | Local temp PostgreSQL 12.2 |
| Genuine hypertables | **6 verified** (extension, catalog, dimensions, chunks) | Remote CI only |
| Remote CI run `52504778296` on `b43f4a2` | **success, 12/12 jobs** | GitHub Actions |

See `DATABASE_MIGRATION_VERIFICATION_REPORT.md` for migration detail,
`V1_2_0_FINAL_RELEASE_DECISION.md` for the final release decision, and
`UPDATED_REMAINING_ISSUES.md` for the open blocker list.
