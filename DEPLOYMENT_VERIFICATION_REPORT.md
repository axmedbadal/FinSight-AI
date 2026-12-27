# Deployment Verification Report - v1.2.0

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot. Later hardening commits `40df9f2`, `19e7570` and `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` on `b20d209` completed **success** across all 11 jobs (lint, typecheck, compile, SAST, security/smoke-api/test on 3.10 and 3.11.15, and Docker build/compose/health/backend assertion/teardown). Release verdict remains **NOT READY FOR RELEASE**; current blockers and evidence are in `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`, `DOCKER_TIMESCALEDB_VERIFICATION.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (base `3858115`; code commits
`ec6c4a1..87a7829`, committed locally)
**Scope:** Local build/static checks, CI workflow updates, and honest status of
runtime deployment items (DEP-1, DEP-2, CI-1).

> **No deployment or release was performed.** No push, PR, merge, tag, release
> or remote CI run exists for v1.2.0. `main` and `v1.1.0` remain untouched.

## 1. Local verification completed

| Check | Result |
|:--|:--|
| `ruff check .` | All checks passed |
| `python -m py_compile main.py` / `compileall` | exit 0 / exit 0 |
| `python scripts/import_smoke.py` | OK: 20 core modules imported |
| Incremental strict mypy (3 modules) | Success: no issues in 3 source files |
| Full test suite (3 CLI smoke files excluded) | **870 passed, 8 warnings in 382.43 s (0:06:22)** |
| Dashboard browser/API/compliance subset (earlier targeted run) | 106 passed (includes Chromium/Playwright) |
| Bandit high/high | exit 0, 0 high findings |
| detect-secrets + check script | clean (0 findings across 321 tracked/new files) |
| Dependency audit (Python 3.10.7) | exit 0; 277 resolved, 0 actionable, 93 blocked on 3.10 |
| CI YAML parse | succeeded; 8 jobs |

## 2. CI workflow changes (not executed remotely)

`.github/workflows/ci.yml` now contains:

- `lint` - ruff.
- `typecheck` - incremental strict mypy gate (QA-1).
- `compile` - `py_compile` + `compileall`.
- `test` - pytest against TimescaleDB service container (existing 3 CLI smoke
  exclusions).
- `smoke-api` - API/startup smoke tests.
- `security` - dependency audit matrix on Python 3.10 and 3.11.
- `sast` - Bandit high-severity/high-confidence + detect-secrets with
  `scripts/check_secrets_scan.py`; uploads JSON artifact via
  `actions/upload-artifact@v7` (adopted from PR #19 after its checks passed).
- `docker` - depends on `lint, typecheck, compile, test, smoke-api`; builds
  images, runs `docker compose up -d`, polls `http://localhost:5000/healthz`
  for up to 60 s, prints logs on failure, and always runs
  `docker compose down -v`.

Docker healthcheck bug fixed: after SEC-1, authenticated
`/api/monitoring/components/status` caused the container healthcheck to receive
401. Added minimal unauthenticated `GET /healthz` (`{"status":"ok"}`), updated
`Dockerfile` healthcheck and `DEPLOYMENT.md`, added regression test
`test_healthz_is_unauthenticated_and_minimal`.

## 3. Items still not verified

| ID | Item | Status / reason |
|:--|:--|:--|
| DEP-1 | Local `docker compose up` runtime smoke | Not run locally: Docker CLI unavailable in this environment. Workflow now runs runtime smoke in CI, but it has not executed remotely. |
| DEP-2 | PostgreSQL/TimescaleDB pipeline E2E | Not run locally: no local PostgreSQL/TimescaleDB runtime; local tests use SQLite. CI `test` job is configured for TimescaleDB but has not run for these commits. |
| CI-1 | Docker job starts containers | Implemented in workflow (build + compose up + `/healthz` poll + teardown); remote execution pending. |
| CI overall | All 8 workflow jobs on pushed commits | Not run; changes are committed locally but not pushed. Python 3.11 audit/install not run locally. |

No deployment readiness or production-traffic claim is made.

## 4. Deployment checklist for maintainer

1. Review the 7 code commits plus documentation commit on
   `v1.2.0-engineering`; confirm PR #20 disposition.
2. With authorization, push branch and let remote CI run all jobs on Python
   3.10 and 3.11, including TimescaleDB tests, security audit, SAST/secret
   scan and Docker runtime `/healthz` smoke.
3. Run local or staging `docker compose up` and PostgreSQL/TimescaleDB E2E if
   not fully covered by CI.
4. Decide whether open items in `UPDATED_REMAINING_ISSUES.md` (especially
   uncalibrated ML default HOLD, live feeds, PERF-1 benchmark) are acceptable
   for release.
5. Only after maintainer authorization: PR, merge, tag and publish. Do not
   modify `main` directly.
