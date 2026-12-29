# v1.2.0 Release Blocker Report

**Date:** 2026-12-29 (reconciled documentation; local verification session dates noted in evidence)
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`; audit baseline HEAD `be4070af21a8f9f208a168db55ff0c7b5cbe005e`; migration evidence code commit `b43f4a20ab74886539f38e98e17e6c007baa75fd`; draft PR #21 open against `main`; `main` and `origin/main` remain `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`)
**Release verdict:** **NOT READY FOR RELEASE**

This reconciliation replaces the earlier 2026-12-24/27 blocker snapshot. The SQLite migration workstream is complete and verified, and genuine TimescaleDB integration is now verified in remote CI. Release remains blocked by the open security, container, readiness, live-feed, and production-ML items below. No application/trading logic or `main` was modified.

---

## 1. What changed since the previous blocker snapshot

| Area | Change / evidence | Status |
|:--|:--|:--|
| SQLite migration tooling | Old `migrate_to_postgres.py` / `migrate_to_timescaledb.py` replaced by fail-closed shared `migration_core.py` plus thin CLI wrappers. All user tables/rows migrated, configurable batches, transactional rollback, idempotent ledger, additive schema compatibility, record-level/SHA-256 verification, safe argparse CLI, secret redaction, explicit exit codes. See `DATABASE_MIGRATION_VERIFICATION_REPORT.md`. | **RESOLVED** |
| Genuine TimescaleDB integration | Remote CI run `52504778296`, job `migration-integration` (`162435482118`), verified extension availability, six genuine hypertables, dimensions/chunks, dry-run, resume, regular-table conversion, and fail-closed incompatible constraints against `timescale/timescaledb:latest-pg16`. | **VERIFIED (remote CI only)** |
| Migration test evidence | 53 unit tests, 17 plain PostgreSQL integration tests (local temp PostgreSQL 12.2), 5 genuine TimescaleDB integration tests (remote CI), 19,769/19,769 real-source rows migrated and verified, idempotent rerun inserted 0 duplicates. | **VERIFIED** |
| Remote CI | Run `52504778296` on code commit `b43f4a2` completed **success**, **12/12 jobs** (lint, typecheck, compile, SAST, security 3.10/3.11.15, smoke-api 3.10/3.11.15, test 3.10/3.11.15, migration-integration, docker). | **VERIFIED** |
| Python 3.11.15/Docker hardening retained | SoupSieve fail-closed boundary, Python 3.11.15 base image, CI smoke/backend checks, SAST/secret-scan fixes from prior hardening commits remain in place. | **VERIFIED** |
| `ROADMAP.md` hygiene | Working tree clean; `ROADMAP.md` matches `main`; the previously reported uncommitted edit is not present. | **RESOLVED** |

Prior migration defects (no row inserts, silent table skips, `--help` executing migrations, schema drift) are fixed; see `DATABASE_MIGRATION_VERIFICATION_REPORT.md` §3 for the defect-to-fix mapping. No stale migration defect claim should be used for release decisions.

---

## 2. Remaining blockers — current classification

| ID | Blocker | Classification | Evidence / status |
|:--|:--|:--|:--|
| B1 | **Dockerfile healthcheck and built-image security audit** | **OPEN** | Remote CI run `52504778296` job `docker` (`162438209437`) passed build, compose start, `/healthz` polling, PostgreSQL backend assertion, and `docker compose down -v`. However, CI polls `/healthz` externally rather than asserting Docker container health from the Dockerfile `HEALTHCHECK`; the healthcheck probes liveness only. No built-image `pip-audit`/image vulnerability scan runs locally or in CI. Local Docker remains unavailable. |
| B2 | **Database readiness versus liveness and silent SQLite fallback** | **OPEN** | `/healthz` returns `200 {"status":"ok"}` unconditionally (`monitoring_system/monitoring_api.py`); there is no readiness endpoint. `db_layer.get_sync_connection()` catches PostgreSQL connection/import errors, logs a warning, sets `_pg_fellback=True`, and uses SQLite; `get_backend_name()` reports `sqlite`. Compose `pg_isready` and the CI backend assertion prove only the healthy PostgreSQL path. |
| B3 | **Database URL password encoding** | **OPEN** | `docker-compose.yml` interpolates `${DB_PASSWORD}` raw into `postgresql://postgres:${DB_PASSWORD}@finsight-db:5432/finsight`. Passwords with URL-reserved characters (`@`, `:`, `/`, `#`, `%`, etc.) would break the URL. CI only tests `ci-test-password`. |
| B4 | **Remaining Python dependency advisories (including Pillow and LightGBM)** | **OPEN** | Python 3.11.15 audit: 0 actionable, **2 no-fix advisories** (`pillow 13.0.0`, `CVE-2026-137940`; `lightgbm 4.7.0`, `CVE-2026-92786`). Python 3.10.20: 0 actionable, **96 blocked advisories** (filelock 44, pillow 43, soupsieve 3, tornado 4, transformers 1, lightgbm 1). CI `security` jobs pass the wrapper because no installable fix exists; this is not zero advisories. No suppression was added. Maintainer acceptance or remediation remains required. |
| B5 | **Live exchange feed verification** | **OPEN** | Binance WS streamer/REST fallback and fail-safe `DEGRADED` feed health exist and are covered by mocked unit tests (`tests/unit/test_data_feed_resilience.py` states all external I/O is mocked). No live Binance/Yahoo connectivity, real WebSocket lifecycle, latency, disconnect, or rate-limit validation was performed. Yahoo remains delayed/fallback. |
| B6 | **Production ML calibration and real historical-data validation** | **OPEN** | Calibration/uncertainty mechanics and chronological split guards are tested with synthetic fixtures only (`ML_VALIDATION_REPORT.md`). No production-trained/calibrated model or real-history validation study exists; uncalibrated meta-labeler output fails closed (`HOLD`). |
| B7 | **Docker non-root execution and image pinning** | **OPEN** | `Dockerfile` has no `USER` (runs as root by default), uses mutable tag `python:3.11.15-slim`, and retains build tooling. `docker-compose.yml` uses floating `timescale/timescaledb:latest-pg16` (not digest-pinned). CI actions use version tags rather than commit SHAs. |
| B8 | **Outstanding `ROADMAP.md` issue** | **RESOLVED** | Current `ROADMAP.md` begins `# Roadmap`; `git diff main...HEAD -- ROADMAP.md` is empty; working tree is clean; no branch commit changed it. The previously noted uncommitted edit is absent. |

**Open blockers:** B1, B2, B3, B4, B5, B6, B7. **Resolved:** B8. **Closed superseded workstreams:** migration script defects (**RESOLVED**), genuine TimescaleDB integration (**VERIFIED remotely**), remote CI status (**VERIFIED**).

---

## 3. Verification evidence (actual results)

### 3.1 Local checks (2026-12-29 session and earlier hardening runs)

| Check | Result |
|:--|:--|
| Migration unit tests | **53 passed** |
| Plain PostgreSQL integration tests (temporary PostgreSQL 12.2) | **17 passed** (371.40 s) |
| Full repository pytest (CI exclusions, Python 3.10.7) | **942 passed, 5 skipped, 8 warnings** (505.07 s), exit 0 |
| Real source `data/monitoring.db` rehearsal to isolated temp PostgreSQL 12.2 | **15/15 tables**, **19,769/19,769 rows**, SHA-256 digests matched, verification `ok: true`, exit 0 |
| Real-source idempotent rerun | **0 inserted**, **19,769 already present**, verified again, exit 0 |
| Ruff / compileall / py_compile | All clean, exit 0 |
| Bandit high/high | No findings |
| Secret scan (migration changes; this docs-only reconciliation) | 0 findings |
| Earlier clean-env hardening checks (2026-12-24/27, Python 3.10.20 and 3.11.15) | `pip check` clean; requirements tests 25 passed each; prior full suite 868 passed, 1 skipped each; audits: 2 no-fix (3.11.15), 96 blocked (3.10.20), 0 actionable both |

The local machine has plain PostgreSQL 12.2 only; it has no Docker, TimescaleDB extension, or TimescaleDB server. The full local 942-test run was on Python 3.10.7; Python 3.10 and 3.11.15 runtime/test coverage is confirmed in remote CI. The three CLI smoke files excluded from local full pytest are run by CI's `smoke-api` jobs.

### 3.2 Remote CI run `52504778296` (code commit `b43f4a2`)

- GitHub Actions API confirms `status=completed`, `conclusion=success`, **12 jobs**, all `success`:
  - `lint` `162435482697`; `typecheck` `162435482518`; `compile` `162435482617`; `sast` `162435482656`.
  - `security (3.10)` `162435482517`; `security (3.11.15)` `162435482550` (both exit 0 via audit wrapper with advisories still reported).
  - `smoke-api (3.10)` `162435482610`; `smoke-api (3.11.15)` `162435482700`.
  - `test (3.10)` `162435482905`; `test (3.11.15)` `162435482568` (both with `MIGRATION_REQUIRE_DATABASE=1`, `MIGRATION_REQUIRE_TIMESCALEDB=1`).
  - `migration-integration` `162435482118` (unit, plain PostgreSQL 16 integration, genuine TimescaleDB integration all successful).
  - `docker` `162438209437` (build, stack start/health endpoint, backend connectivity, teardown all successful).
- A docs-only commit (`be4070a`, migration verification report) was pushed on top of `b43f4a2` and also completed **success** in run `52509975127` (updated `2026-12-29T11:35:48Z`) across **12/12 jobs**; this reconciliation is a further docs-only commit. They do not change the migration evidence commit or test results above.

---

## 4. Assumptions and limits of evidence

- Genuine TimescaleDB extension/hypertable behavior is verified **remotely only** via the CI service image. Local evidence remains plain PostgreSQL 12.2. Do not claim local TimescaleDB proof.
- Docker build/compose runtime is verified **remotely only**; local Docker is unavailable. The built image has not been independently vulnerability-audited, and the Dockerfile `HEALTHCHECK` status has not been asserted.
- The migration rehearsal used the local `data/monitoring.db` read-only against a temporary dropped PostgreSQL database; no production database, production credentials, local `finsight` database, or repository data was mutated.
- No live exchange feed, real-money trading, production ML training/calibration study, or production deployment was performed.
- Passing CI proves the configured tests/gates passed, not zero vulnerabilities, trading profitability, or live-trading readiness.
- Temporary local PostgreSQL clusters/databases were isolated and dropped; no secrets are reproduced in reports.

---

## 5. Conditions to change the verdict to release-ready

1. **B4:** Remediate or obtain explicit maintainer risk acceptance for the two no-fix advisories (Pillow/LightGBM) and the Python 3.10 blocked set; keep advisories visible and do not suppress them.
2. **B1:** Verify Dockerfile `HEALTHCHECK` actually reports healthy at container runtime and run a built-image vulnerability/dependency audit.
3. **B2:** Add/test a database readiness check and backend/fail-fast policy, or explicitly accept liveness-only `/healthz` plus fallback with documented operational safeguards.
4. **B3:** URL-encode password handling or support a full `DATABASE_URL` secret; test reserved-character passwords.
5. **B7:** Run container as non-root and pin base/TimescaleDB images (prefer digests); re-verify compose smoke.
6. **B5/B6:** Complete live-feed/paper validation and real-history ML calibration, or explicitly scope v1.2.0 to paper/research mode with fail-closed behavior and no live-trading/production-ML claims.
7. Keep all 12 CI jobs green on the release commit, review `DATABASE_MIGRATION_VERIFICATION_REPORT.md` and `V1_2_0_FINAL_RELEASE_DECISION.md`, and obtain explicit authorization to mark PR #21 ready, merge, tag, and release.

**Bottom line:** Migration implementation and genuine TimescaleDB integration are verified and remote CI is green with 12/12 jobs, but v1.2.0 is not release-ready until B1–B7 are resolved or explicitly accepted and merge/tag/release are authorized. `main` remains untouched and PR #21 remains open as a draft.
