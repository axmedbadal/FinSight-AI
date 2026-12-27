# v1.2.0 Release Blocker Report

**Date:** 2026-12-24 (local verification session; EAT timestamps); updated 2026-12-27 for remote CI run `52031925650` (code head `b20d209`) and docs-only run `52153083074` (head `4ed2c76`)
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`; extends `870fb79`; base `v1.2.0-engineering` at `99db06b`; draft PR #21 open against `main`, latest head `4ed2c76`; `main` and `origin/main` remain `3858115`)
**Release verdict:** **NOT READY FOR RELEASE**

This pass resolved several security/CI configuration gaps and completed substantial local verification against both Python floors and a real plain PostgreSQL 12.2 server. Remote CI is now **green**: run `52031925650` on pushed commit `b20d209` (2026-12-27T00:31:44Z-00:45:12Z, `pull_request` event) completed **success** across all 11 jobs, including remote Docker image build, compose stack startup, `/healthz` response, PostgreSQL backend assertion, and `docker compose down -v` teardown. Release remains blocked because real TimescaleDB extension/hypertable behavior, liveness-only `/healthz` with silent SQLite fallback, and broken SQLite-to-TimescaleDB/PostgreSQL migration tooling are not release-ready/verified, and documented dependency advisories remain (plus built-image audit, live feeds and production ML calibration).

---

## 1. What changed in this pass

| File | Change | Why |
|:--|:--|:--|
| `requirements.txt` | `soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11"` (was gated `>= "3.11.5"`); comment updated | Makes Python 3.11.0-3.11.4 fail dependency resolution instead of silently falling back to vulnerable SoupSieve 3.0.1. Python 3.10 remains installable with documented blocked advisories; Python 3.11.5+ gets the patched floor. |
| `tests/test_requirements_parse.py` | Updated SoupSieve test; added 3.11.4 marker duplicate check | Regression guard for the fail-closed boundary and patched floor. |
| `Dockerfile` | Base image changed from `python:3.10-slim` to `python:3.11.15-slim` with explanatory comment (initially `3.11.9`, then updated to a runner-available release) | Container runs the hardened Python 3.11.5+ dependency path. Code remains 3.10-compatible. Build verified in remote CI run `52031925650`; Docker unavailable locally. |
| `.github/workflows/ci.yml` | `smoke-api` now runs a `["3.10", "3.11.15"]` matrix with `pip check`; `test`/`security` matrices use `3.11.15`; `docker` job adds a `Verify PostgreSQL backend connectivity` step after health check and passes `DB_PASSWORD` to the always-run teardown | Expands smoke coverage to both interpreters and makes the compose smoke actually assert the app connected via `timescaledb` rather than silently falling back to SQLite. All jobs verified green in remote CI run `52031925650`. |
| `api_integration_validation.py` | Added explicit `# pragma: allowlist secret` to four synthetic secret-fixture lines and the synthetic env string | `sast` detect-secrets flagged the test-only placeholders as false positives; scanning confirmed no real secrets. Verified clean in remote CI runs `51950191337` and `52031925650`. |
| `SECURITY_REMEDIATION_REPORT.md` | New report | Advisory inventory, mitigations, SoupSieve remediation, corrected 3.11 counts. |
| `DOCKER_TIMESCALEDB_VERIFICATION.md` | New report | Docker/compose review and local PostgreSQL/TimescaleDB verification results, including gaps and migration defects. |
| `V1_2_0_RELEASE_BLOCKER_REPORT.md` | New report (this file) | Consolidated blocker/verification verdict. |
| `UPDATED_REMAINING_ISSUES.md` and selected status docs | Updated | Replace stale 0-advisory/24-test claims and reflect new blockers/evidence. |

No application/trading logic was changed. Fail-closed trading behavior and paper-only execution were not modified; no real-money trading was enabled. `ROADMAP.md` remained untouched and unstaged. Hardening commits `40df9f2`, `19e7570` and `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening` under explicit authorization; draft PR #21 is open against `main`. No merge, tag, release, or `main` modification was performed.

---

## 2. Release blockers (open)

| # | Blocker | Evidence / status |
|:--|:--|:--|
| B1 | **Docker build/compose runtime (local not run; verified remotely)** | Remote CI run `52031925650` on `b20d209`, job `docker` id `160881991668`: `Build images` success (00:36:50-00:44:23Z), `Start stack and verify dashboard health` success (00:44:23-00:44:58Z: `timescale/timescaledb:latest-pg16` pulled, `finsight-db` healthy, `finsight` started, `dashboard /healthz responded`), `Verify PostgreSQL backend connectivity` success (`PostgreSQL backend verified`, 00:44:59Z), `Stop stack` success (`docker compose down -v`, containers/volume/network removed, 00:45:09Z). Local Docker remains unavailable; Dockerfile `HEALTHCHECK` execution and built-image `pip-audit` are still untested. |
| B2 | **Real TimescaleDB extension/hypertable conversion unverified** | Local verification used a temporary plain **PostgreSQL 12.2** cluster on `127.0.0.1:55432` (trust auth), not TimescaleDB. `create_hypertable()` failed with `function ... does not exist`; `TimescaleDBBackend._create_hypertables` swallowed the error (debug log) and tables remained ordinary PostgreSQL tables (`relkind='r'`). Plain PostgreSQL connectivity, schema creation, sync/async queries, and SQLite fallback were verified. Remote CI `test` jobs ran with the `timescale/timescaledb:latest-pg16` service and passed, and compose backend connectivity passed, but there is still no explicit `CREATE EXTENSION timescaledb`/`create_hypertable`/hypertable/retention/benchmark assertion. Real TimescaleDB extension behavior and hypertables remain **NOT EXPLICITLY VERIFIED**. |
| B3 | **Migration scripts are unsafe/incomplete** | Controlled tests on synthetic SQLite data against temp PostgreSQL 12.2 found: (a) `migrate_to_timescaledb.py` creates schema and attempts hypertables but **does not insert source rows** despite docstring claims (source rows 1 each for `metrics`/`alerts`/`signal_performance`; target ended with `alerts=0`, `signal_performance=0`; only 100 benchmark rows in `metrics`) and still exits 0; (b) `migrate_to_postgres.py` exits 0 "COMPLETE" while silently `SKIP`ping `alerts` (`TEXT` id `sample_alert_1` into integer `SERIAL` schema) and `signal_performance` (integer `executed` into boolean), migrating only 1 of 3 synthetic rows, and its 100-writer benchmark reported 99/100 successful with `Zero locks: False`. Its target schema also disagrees with the app's `alerts.id TEXT` schema. Scripts have no argument parsing (`--help` executes a migration). Not production-ready. |
| B4 | **Remote CI (green)** | Run `52031925650` on `b20d209` completed **success** (2026-12-27T00:45:12Z) across all 11 jobs: `lint`, `typecheck`, `compile`, `sast`, `security (3.10)`, `security (3.11.15)`, `smoke-api (3.10)`, `smoke-api (3.11.15)`, `test (3.10)`, `test (3.11.15)`, `docker`. Docs-only head `4ed2c76` also completed **success** in run `52153083074` (2026-12-27T18:33:07Z-18:43:55Z, all 11 jobs green). Earlier runs: `51947386671` (`40df9f2`) failed `sast` on four synthetic secret fixtures and all `3.11.9` jobs because `3.11.9` was unavailable on Ubuntu 26.04; `51950191337` (`19e7570`) passed 10 jobs and Docker build/start/health/backend assertion but failed Docker teardown (`DB_PASSWORD` missing); `52152217662` (docs commit `1552a7d`) failed `sast` on a documentation-line false positive, fixed in `4ed2c76`. Workflow defects were fixed (`19e7570`, `b20d209`) and verified in `52031925650`/`52153083074`. |
| B5 | **Residual dependency advisories** | Python 3.11.15 audit reports 2 no-fix advisories (`pillow CVE-2026-137940`, `lightgbm CVE-2026-92786`), 0 actionable; remote CI `security (3.11.15)` (run `52031925650`) confirms both non-actionable advisories. Python 3.10.20 reports 96 blocked advisories (no installable fix on 3.10); remote CI `security (3.10)` reports the blocked set. Python 3.11.0-3.11.4 intentionally fails requirements resolution (fail-closed). Maintainer acceptance of residual risk is still required. See `SECURITY_REMEDIATION_REPORT.md`. |
| B6 | **Health check is liveness-only** | `/healthz` returns `200 {"status":"ok"}` unconditionally and does not verify DB connectivity. `db_layer.get_sync_connection` silently falls back to SQLite on PostgreSQL failure, so a container could be "healthy" on `/healthz` while using SQLite. Compose has a `pg_isready` dependency, and CI's separate backend assertion passed in runs `51950191337` and `52031925650`, but the runtime healthcheck itself still does not verify DB readiness; no readiness endpoint was added. |
| B7 | **Compose `DATABASE_URL` password interpolation** | Password is interpolated raw into `postgresql://postgres:${DB_PASSWORD}@...`; reserved URL characters (`@`, `:`, `/`, `#`, `%`) would break the URL. CI only exercises `ci-test-password`. Use URL-encoded password or a full `DATABASE_URL` secret for production. |

Other previously documented release gates remain open: real exchange/feed validation, production-trained/calibrated ML model, residual advisory acceptance, built-image audit, Dockerfile hardening/non-root runtime, unrelated dirty `ROADMAP.md` resolution, and maintainer authorization to mark PR #21 ready/merge/tag/release.

---

## 3. Local verification completed (all verified unless marked NOT RUN)

### 3.1 Test suites and static checks

| Check | Python 3.11.15 clean venv | Python 3.10.20 clean venv |
|:--|:--|:--|
| Requirements tests | **25 passed in 1.52s** | **25 passed in 1.05s** |
| Full pytest (CI exclusions: 3 CLI smoke files; `--timeout=120`) | **868 passed, 1 skipped, 35 warnings in 173.39s (0:02:53)** | **868 passed, 1 skipped, 4 warnings in 158.64s (0:02:38)** |
| Smoke API (`tests/test_monitoring_api_endpoints.py` + `tests/test_monitor_startup_smoke.py`) | **33 passed, 2 skipped, 1 warning in 59.49s** | **33 passed, 2 skipped, 1 warning in 64.28s** |
| Targeted security/auth (`test_security_hardening.py` + `test_monitoring_auth.py`) | **20 passed in 18.48s** | Included in full suite; not separately timed |
| `pip check` | No broken requirements found (exit 0) | No broken requirements found (exit 0) |
| Import smoke (`scripts/import_smoke.py`) | 20 core modules imported (exit 0) | 20 core modules imported (exit 0) |
| Ruff (`python -m ruff check .`) | All checks passed (exit 0) | All checks passed (exit 0) |
| Compile (`compileall` + `main.py` via prior/py_compile) | exit 0 | exit 0 |

Full-suite and smoke runs used an isolated fresh `finsight_test` database on temporary plain PostgreSQL 12.2 with `DB_BACKEND=timescaledb` and `DATABASE_URL` explicitly overridden to the temp cluster. The skip is the optional Playwright browser test (`tests/browser/test_dashboard_browser.py`). The count increased from prior 867 to 868 because the requirements test matrix gained the Python 3.11.4 case. The 2 skipped in smoke API are existing skips in the endpoint/startup smoke selection.

### 3.2 PostgreSQL and fallback checks (verified)

| Check | Result |
|:--|:--|
| Sync `db_layer.get_sync_connection()` against temp PG 12.2 | Returned `db_layer._Psycopg2Wrapper`; `_pg_fellback=False`; `get_backend_name()=="timescaledb"`; `SELECT 1` -> `(1,)`; version `12.2`. |
| Monitoring schema init against temp PG | Import of `monitoring_system.monitoring_api` created 6 tables in `public`: `alerts, metrics, model_performance, risk_metrics, signal_performance, system_health`; backend remained `timescaledb`. |
| API with PG backend | Flask test client: `/healthz` -> 200 `{"status":"ok"}`; authenticated `/api/monitoring/summary` -> 200 with data. |
| Async `TimescaleDBBackend` | asyncpg pool connected; `fetchone('SELECT 1')` -> `{'x': 1}`; insert/select count worked; disconnect/reconnect worked; hypertable call failure on plain PG was caught; metrics remained plain table (`relkind b'r'`). |
| SQLite fallback | With unreachable `DATABASE_URL`, `get_sync_connection()` returned `sqlite3.Connection`, `_pg_fellback=True`, `get_backend_name()=="sqlite"`, CRUD on temp SQLite path worked. |
| Migrations | Negative findings recorded in blocker B3; controlled synthetic tests run from a temp working directory so no repository data files were intentionally modified. |
| Temp cluster lifecycle | Temporary server started on loopback port 55432 with trust auth; stopped before final report/commit. No real TimescaleDB installed. |

### 3.3 CI configuration and remote CI execution (verified)

- YAML parse succeeded: jobs `['compile', 'docker', 'lint', 'sast', 'security', 'smoke-api', 'test', 'typecheck']`.
- Existing `test` and `security` matrices both include `3.10` and `3.11.15`; test job keeps TimescaleDB service with `DATABASE_URL=postgresql://postgres:testpass@localhost:5432/finsight`.
- Updated `smoke-api` matrix includes `3.10` and `3.11.15`, runs `pip check` then the two smoke test files.
- `sast` runs Bandit high/high and detect-secrets; `docker` builds, starts compose, polls `/healthz` (30 x 2s), asserts the app backend is `timescaledb` with `SELECT 1`, then `docker compose down -v` with `DB_PASSWORD` supplied.
- Security job audits requirement files through the pip-audit wrapper; exit 0 means no *installable/actionable* fix, not zero advisories. Remote run `52031925650` confirms the 2 non-actionable advisories on 3.11.15 (`pillow CVE-2026-137940`, `lightgbm CVE-2026-92786`) and the blocked advisories on 3.10.
- **Remote CI run `52031925650` (head `b20d209`, created 2026-12-27T00:31:44Z, updated 2026-12-27T00:45:12Z): completed `success`; all 11 jobs completed `success`:**
  - `lint` (id `160880212262`), `typecheck` (id `160880212511`), `compile` (id `160880212464`), `sast` (id `160880212547`: `Secret scan clean (0 files with findings)`, artifact `17944602147` uploaded).
  - `security (3.10)` (id `160880212439`, blocked advisories reported, exit 0) and `security (3.11.15)` (id `160880212416`, 2 non-actionable advisories reported, exit 0).
  - `smoke-api (3.10)` (id `160880212510`: 33 passed, 2 skipped) and `smoke-api (3.11.15)` (id `160880212488`: 33 passed, 2 skipped).
  - `test (3.10)` (id `160880212537`: 868 passed, 1 skipped, 4 warnings) and `test (3.11.15)` (id `160880212534`: 868 passed, 1 skipped, 33 warnings).
  - `docker` (id `160881991668`, 00:36:48-00:45:11Z): build 00:36:50-00:44:23Z; `timescale/timescaledb:latest-pg16` pulled, `finsight-db` healthy, `finsight` started; `dashboard /healthz responded` at 00:44:58Z; `PostgreSQL backend verified` at 00:44:59Z; `docker compose down -v` removed containers/volume/network by 00:45:09Z.
- Earlier remote CI runs (retained for history): `51947386671` on `40df9f2` failed `sast` (four synthetic fixture findings in `api_integration_validation.py`) and all `3.11.9` jobs (`setup-python`: version `3.11.9` not found for Ubuntu 26.04), `docker` skipped; `51950191337` on `19e7570` passed 10 non-Docker jobs and Docker build/start/health/backend assertion but failed only at teardown (`docker compose down -v` required `DB_PASSWORD`), fixed in `b20d209`.
- **Docs-only head verification:** commits `1552a7d` (docs update) and `4ed2c76` (fix wording false positive in `SECURITY_AUDIT.md`) were pushed; PR #21 head is `4ed2c76`. Run `52152217662` on `1552a7d` failed `sast` (documentation line flagged as false-positive keyword) and was cancelled after the fix push. Run `52153083074` on `4ed2c76` (created 2026-12-27T18:33:07Z, updated 18:43:55Z) completed **success** across all 11 jobs, including `sast` and `docker` job id `161270117048` (18:37:44-18:43:55Z, build/start/health/backend assertion/teardown green). No merge, tag or release; PR #21 remains open and draft.

---

## 4. Assumptions and limits of evidence

- Plain PostgreSQL 12.2 is not TimescaleDB; successful basic SQL and schema tests do not prove TimescaleDB extension behavior, hypertable conversion, compression, retention, or concurrent-write performance. Remote CI passed with the TimescaleDB image but also does not explicitly assert extension/hypertable creation.
- Temp PostgreSQL trust authentication does not test password/md5 auth or the compose `DATABASE_URL` password interpolation path with special characters; remote CI only uses `ci-test-password`.
- Exact runner Python `3.11.15` in CI now matches the local clean 3.11.15 venv; local clean 3.10 evidence is Python 3.10.20.
- Full local test/dev requirements were preinstalled in clean venvs before this pass; no fresh full dependency reinstall was performed locally after the small requirements marker edit. The changed requirement was validated with static marker tests and pip download probes; remote CI installed dependencies fresh on both Python 3.10 and 3.11.15 and passed.
- The local repository has a developer `.env` with database settings; commands that needed isolation explicitly overrode environment variables. No secrets are reproduced in reports.
- **Disclosure of local side effect:** initial inspection invoked `migrate_to_timescaledb.py --help` and `migrate_to_postgres.py --help`. Because these scripts have no argument parser, both executed against the developer's local PostgreSQL 12 service `finsight` database using the shell environment's existing `DATABASE_URL` (potentially adding/skipping rows per their defective logic). No repository source file changed; the generated ignored `timescaledb_benchmark_results.json` was deleted. All controlled migration evidence in this report was then collected in a temp working directory against an isolated temp PostgreSQL cluster. The migration scripts should not be run again until fixed.
- Historical reports dated 2026-12-21 contain stale 0-advisory/24-test counts; this report, `SECURITY_REMEDIATION_REPORT.md`, `DOCKER_TIMESCALEDB_VERIFICATION.md` and `UPDATED_REMAINING_ISSUES.md` are authoritative for this pass.

---

## 5. Conditions to change the verdict to release-ready

1. Fix or explicitly disable/document `migrate_to_timescaledb.py` and `migrate_to_postgres.py`; add argument handling so `--help` is safe; align migration target types with `_MONITORING_SCHEMA`; make failed/skipped table migration fail non-zero.
2. Remote Docker/compose smoke is now green (run `52031925650`: build, `up -d`, `/healthz`, backend assertion, `down -v`); remaining container follow-ups: run/verify Dockerfile `HEALTHCHECK`, audit the built image (`pip-audit`), consider pinning the TimescaleDB image digest/tag, and URL-encode password handling or pass full `DATABASE_URL`.
3. Run real TimescaleDB extension validation: `CREATE EXTENSION timescaledb`, `create_hypertable` success (or explicit documented fallback), schema init, API queries, retention/benchmark if claimed.
4. Remote CI is green on Python 3.10 and 3.11.15 (`test`, `smoke-api`, `security`, `sast`, `docker`, `lint`, `typecheck`, `compile`); keep it green for subsequent changes.
5. Review and accept residual security advisories (`pillow` no-fix, `lightgbm` no-fix; 3.10 blocked set) or land targeted mitigations (e.g., prune unused `lightgbm`, add image audit), then update docs accordingly. Also complete live-feed and production ML calibration verification.
6. Confirm `/healthz` liveness-only expectation or add a separate PostgreSQL readiness probe; resolve unrelated `ROADMAP.md` with maintainer before committing anything else.

**Bottom line:** local verification, remote CI (all 11 jobs including Docker smoke) and security hardening are complete for this branch, and draft PR #21 is open with remote CI green. v1.2.0 should not be tagged/released until the remaining blockers above (real TimescaleDB extension/hypertables, migration scripts, liveness-only health/silent fallback, residual advisory acceptance, built-image audit, live feeds/ML calibration) are closed or explicitly accepted, and merge/tag/release are explicitly authorized.
