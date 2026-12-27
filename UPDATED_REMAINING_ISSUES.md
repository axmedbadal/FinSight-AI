# Updated Remaining Issues - v1.2.0 Engineering Branch

**Last updated:** 2026-12-27 (remote CI run `52031925650` on code head `b20d209` and docs-only run `52153083074` on head `4ed2c76` green; local verification 2026-12-24; local EAT timestamps)
**Branch:** `v1.2.0-deps-ci-hardening` (from `v1.2.0-engineering` at `99db06b`; pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 open against `main` with head `4ed2c76`; `main` and `origin/main` remain `3858115`; `main` untouched)
**Status:** Hardening commits `40df9f2`, `19e7570` and `b20d209` are pushed, followed by docs-only commits `1552a7d` and `4ed2c76` (PR #21 head). Draft PR #21 is open (not ready for merge; still draft). Remote CI run `52031925650` (2026-12-27T00:31:44Z-00:45:12Z, `pull_request` event, code head `b20d209`) completed **success** across all 11 jobs: `lint`, `typecheck`, `compile`, `sast`, `security (3.10)`, `security (3.11.15)`, `smoke-api (3.10)`, `smoke-api (3.11.15)`, `test (3.10)` (868 passed, 1 skipped), `test (3.11.15)` (868 passed, 1 skipped), and `docker` (build, compose up, `/healthz` response, `PostgreSQL backend verified`, teardown `down -v` all green). Docs-only head `4ed2c76` also completed **success** in run `52153083074` (2026-12-27T18:33:07Z-18:43:55Z) across all 11 jobs. No merge, tag or release has occurred. Latest published release remains `v1.1.0`.
**Release verdict:** **NOT READY FOR RELEASE.**

Authoritative reports for this pass:
- `V1_2_0_RELEASE_BLOCKER_REPORT.md`
- `SECURITY_REMEDIATION_REPORT.md`
- `DOCKER_TIMESCALEDB_VERIFICATION.md`
- `SECURITY_AUDIT.md`, `PYTHON_311_CI_VERIFICATION.md`, `DEPENDENCY_COMPATIBILITY_REPORT.md` (updated/superseded notes)

---

## 1. Release gates

| Gate | Status | Notes |
|:--|:--|:--|
| Commit and push hardening changes | Completed | `40df9f2` (SoupSieve fail-closed marker, tests, Docker/CI changes, reports), `19e7570` (Python 3.11.15 matrix/base and SAST fixture allowlists), `b20d209` (Docker teardown `DB_PASSWORD`). Pushed to `origin/v1.2.0-deps-ci-hardening`. |
| Draft PR review | Draft open / not merge-ready | Draft PR #21 targets `main`. Do not mark ready/merge without explicit maintainer authorization. `main` untouched. |
| Remote CI on pushed commit | **Green** | Run `52031925650` on code head `b20d209` completed **success** (2026-12-27T00:45:12Z): all 11 jobs passed, including `sast`, both 3.10/3.11.15 matrix jobs, and `docker` (build, compose up, `/healthz`, backend assertion, teardown). Docs-only head `4ed2c76` also completed **success** in run `52153083074` (2026-12-27T18:43:55Z), all 11 jobs green. Earlier runs: `51947386671` (`40df9f2`) failed `sast` on 4 synthetic fixtures and all `3.11.9` jobs (runner lacks 3.11.9); `51950191337` (`19e7570`) passed 10 non-Docker jobs and Docker build/start/health/backend, failed only at teardown (`DB_PASSWORD` missing); `52152217662` (docs commit `1552a7d`) failed `sast` on a documentation line and was cancelled after `4ed2c76` fixed it. Workflow defects are fixed and verified in `52031925650`/`52153083074`. |
| Merge and tag `v1.2.0` / GitHub release | Not implemented / blocked | Remote CI is green, but release still requires resolution/acceptance of remaining blockers (B2/B3/B5/B6/B7) and explicit maintainer authorization. `main` untouched. |
| Docker runtime (`compose up` + `/healthz` + backend assertion) | **Verified in remote CI; NOT RUN locally** | Docker/Podman/Desktop absent and no WSL distro locally. CI run `52031925650` (`docker` job id `160881991668`) built the image (step 3, 00:36:50-00:44:23Z), started `timescale/timescaledb:latest-pg16` and `finsight` (healthy), observed `/healthz` response (`dashboard /healthz responded`, 00:44:58Z), ran `PostgreSQL backend verified` (00:44:59Z), and completed `docker compose down -v` teardown (00:45:09Z). |
| Real TimescaleDB extension / hypertables | **NOT explicitly verified** | No TimescaleDB extension locally; local tests used plain PostgreSQL 12.2 where `create_hypertable` failed and was caught (`relkind='r'`). Remote `test` jobs passed with the `timescale/timescaledb:latest-pg16` service and compose backend check passed, but no explicit extension/hypertable assertion exists. Retention/benchmark remain unverified. |
| Plain PostgreSQL connectivity and schema | **Completed locally** | Temp isolated PostgreSQL 12.2 cluster on loopback 55432, trust auth; sync psycopg2 wrapper, asyncpg pool, 6-table schema init, `/api/monitoring/summary` 200, `/healthz` 200, SQLite fallback all verified. Temp server stopped before commit. |
| SQLite migration scripts | **FAILED VALIDATION / blocker** | Controlled synthetic tests: `migrate_to_timescaledb.py` does not insert source rows (target `alerts=0`, `signal_performance=0`, only 100 benchmark metrics) and exits 0; `migrate_to_postgres.py` silently SKIPs `alerts` (TEXT id vs SERIAL) and `signal_performance` (int vs boolean) and exits 0 "COMPLETE"; both lack argument parsing (`--help` executes migration). Not production-ready. |
| Python 3.11.15 clean-env verification | **Completed locally** | `pip check` clean; import smoke 20 modules; compile; Ruff; requirements tests **25 passed**; full suite **868 passed, 1 skipped, 35 warnings in 173.39s**; smoke-api **33 passed, 2 skipped** (59.49s); targeted security/auth **20 passed**; audit exit 0, 273 resolved, **2 blocked no-fix advisories** (`pillow` CVE-2026-137940, `lightgbm` CVE-2026-92786). |
| Python 3.10.20 clean-env verification | **Completed locally** | `pip check` clean; import smoke 20 modules; compile; Ruff; requirements tests **25 passed**; full suite **868 passed, 1 skipped, 4 warnings in 158.64s**; smoke-api **33 passed, 2 skipped** (64.28s); audit exit 0, 277 resolved, 0 actionable, **96 blocked advisories**. |
| Python 3.11.0-3.11.4 dependency resolution | **Blocked intentionally (fail-closed)** | `soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11"` is selected on all 3.11.x; pip resolution fails on 3.11.0-3.11.4 because 4.x requires >=3.11.5. Verified pip probe: 3.11.4 fails, 3.11.5 downloads 4.1.6. |
| Health check DB readiness | Open risk | `/healthz` is liveness-only (`{"status":"ok"}`); does not verify DB. App silently falls back to SQLite if PostgreSQL connection fails. Compose has `pg_isready`; CI has a separate backend assertion that passed in runs `51950191337` and `52031925650`. Production readiness probe still absent. |
| Social preview upload (OSS-1) | Not implemented | Manual GitHub Settings action pending. |
| Unrelated `ROADMAP.md` edit (`ioe` prefix) | Preserved / open | Left untouched and uncommitted; excluded from all hardening commits. |

Release rule: remote CI is green on `b20d209`, but release only after real TimescaleDB checks are completed or explicitly accepted, migration defects are fixed or explicitly de-scoped, residual advisories are accepted by maintainer, and merge/tag/release are authorized.

---

## 2. Completed + verified in this pass / branch

| Area | Change / result | Evidence |
|:--|:--|:--|
| Safety guard for SoupSieve prefix range | `requirements.txt` line changed to `soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11"`; 3.11.0-3.11.4 now fail resolution instead of resolving vulnerable 3.0.1; 3.10 unaffected/blocked; 3.11.5+ gets 4.1.6 | `SECURITY_REMEDIATION_REPORT.md`, pip download probes, `tests/test_requirements_parse.py` (25 passed both) |
| Requirements regression tests | Added 3.11.4 no-duplicate marker case; updated SoupSieve test to assert fail-closed selection on 3.11.0/3.11.4 and floor >=4.1.4; rejects 3.0.1 | `tests/test_requirements_parse.py` |
| Docker base upgrade | `Dockerfile` base changed `python:3.10-slim` -> `python:3.11.15-slim` (initial commit used 3.11.9; updated to an available runner-matching release); image installs runtime `requirements.txt` only | `Dockerfile`; remote CI build passed in runs `51950191337` and `52031925650`; local Docker unavailable |
| CI smoke coverage | `smoke-api` matrix `["3.10", "3.11.15"]` with `pip check` before smoke tests; test/security matrices also use `3.11.15` | `.github/workflows/ci.yml`; run `52031925650` `smoke-api`, `test`, `security` green on both (remote test runs: 868 passed, 1 skipped on each; smoke-api 33 passed, 2 skipped on each) |
| Secret-scan fixture fix | Inline `# pragma: allowlist secret` on four synthetic fixture assignments in `api_integration_validation.py` (`API_KEY`, `DATABASE_PASSWORD`, `JWT_SECRET`, `ENCRYPTION_KEY`, test env string) after `sast` reported 4 false-positive findings; no real secrets present | `api_integration_validation.py`, artifact `17911339085`, runs `51950191337` and `52031925650` `sast` green (secret scan clean, 0 files with findings) |
| CI Docker backend assertion | Docker job builds, starts compose, polls `/healthz`, asserts `get_backend_name() == "timescaledb"` and `SELECT 1`; teardown step receives `DB_PASSWORD` | `.github/workflows/ci.yml`; run `52031925650` `docker` job green through build, up, `/healthz` response, `PostgreSQL backend verified`, and `docker compose down -v` |
| PostgreSQL sync/async/fallback | Verified temp PG12.2: `_Psycopg2Wrapper`, 6 app tables, asyncpg pool CRUD, hypertable failure graceful, bad URL -> SQLite fallback + backend name `sqlite` | `DOCKER_TIMESCALEDB_VERIFICATION.md` |
| Local test runs | Both Python full suites 868 passed/1 skipped (excluding 3 CLI smoke files); smoke-api 33 passed/2 skipped on both; targeted security/auth 20 passed; requirements 25 passed; pip check/import smoke/compile/Ruff pass both | `V1_2_0_RELEASE_BLOCKER_REPORT.md` |
| Audit reporting corrections | 3.11.15 audit was incorrectly recorded as 0 advisories in prior docs; actual is 2 no-fix advisories (plus 0 actionable); 3.10 is 96 blocked advisories; both audits exit 0 with reports printed | `SECURITY_REMEDIATION_REPORT.md`, `audit311_final.json`/`audit310_final.json` (temp evidence) |
| Prior hardening retained | Socket.IO auth/rate limit, `/healthz`, marker-gated pandas/NumPy/pillow/filelock/tornado, Socket.IO test-client compatibility, SAST/secret scan, fail-closed trading behavior | Earlier commits/reports and full suite rerun |

Earlier v1.1.0 fixes and 7 prior v1.2.0 code commits remain in baseline and passed the full suite.

---

## 3. Blocking issues / not verified

| # | Issue | Status / risk |
|:--|:--|:--|
| B1 | Docker build/compose runtime | **Verified in remote CI run `52031925650`** (`docker` job id `160881991668`): image build, compose stack start (`timescale/timescaledb:latest-pg16` healthy + `finsight`), `/healthz` response, PostgreSQL backend assertion (`PostgreSQL backend verified`), and `docker compose down -v` teardown all succeeded. **Locally NOT RUN** (Docker absent). Not verified: Dockerfile `HEALTHCHECK` execution and built-image `pip-audit`. |
| B2 | Real TimescaleDB extension and hypertable conversion | **NOT explicitly verified**. Local verification used plain PostgreSQL 12.2 (`create_hypertable` failed and was caught; `relkind='r'`). Remote `test` jobs passed with `timescale/timescaledb:latest-pg16` and compose backend assertion passed, but no direct extension/hypertable/retention assertion. |
| B3 | Migration scripts unsafe/incomplete | `migrate_to_timescaledb.py` never inserts source rows but exits 0; `migrate_to_postgres.py` skips `alerts`/`signal_performance` type mismatches and exits 0 `COMPLETE`; no argparse (`--help` executes); target schema diverges from app. Must fix before claiming migration support. |
| B4 | Remote CI | **Green.** Run `52031925650` on `b20d209` completed success across all 11 jobs (lint, typecheck, compile, sast, security 3.10/3.11.15, smoke-api 3.10/3.11.15, test 3.10/3.11.15, docker). Earlier failures in `51947386671` (`sast` fixtures; unavailable `3.11.9`) and `51950191337` (Docker teardown `DB_PASSWORD`) were fixed in `19e7570`/`b20d209` and verified green in `52031925650`. |
| B5 | Residual dependency advisories | 3.11.15: 2 no-fix advisories (`pillow 13.0.0` CVE-2026-137940; `lightgbm 4.7.0` CVE-2026-92786) - reported but no fix exists. 3.10.20: 96 blocked advisories (filelock 44, pillow 43, soupsieve 3, tornado 4, transformers 1, lightgbm 1). 3.11.0-3.11.4 fail resolution intentionally. No vulnerability suppression added. |
| B6 | `/healthz` liveness only / silent fallback | `/healthz` does not verify DB; app logs warning and falls back to SQLite if PG unavailable (`_pg_fellback=True`, backend reported `sqlite`). A container can be 200 healthy on SQLite. CI backend step now passed, but production readiness probe/decision remains open. |
| B7 | Compose `DATABASE_URL` password interpolation | Password inserted raw into URL; reserved URL characters break connection. Use URL-encoded password or full `DATABASE_URL` secret. Not tested with special characters. |

---

## 4. Residual security / architecture risks

| ID | Issue | Notes / risk |
|:--|:--|:--|
| SEC-DEP | Python 3.10 public/networked deployment | 96 blocked advisories; patched filelock/pillow/soupsieve/tornado/transformers floors require newer Python; two no-fix advisories (one Pillow, one LightGBM). Use Python 3.11.5+ for hardened deployments; 3.10 is legacy/local floor. |
| SEC-NOFIX | No-fix Pillow CVE-2026-137940 and LightGBM CVE-2026-92786 | Pillow usage limited to trusted repo static preview script; no untrusted image ingestion found. LightGBM has no tracked Python import/usage; candidate for dependency pruning in a separate reviewed change. Advisories remain reported. |
| SEC-SOUP | SoupSieve CSS-selector engine | App uses BeautifulSoup with `html.parser`; no `.select()`/`.select_one()` usage found, so selector engine appears unreachable; 3.11.5+ resolves 4.1.6 (0 advisories); 3.10 blocked. |
| SEC-FILELOCK | filelock on 3.10 | App uses `FileLock` (not soft/read-write variants named by many advisories); 44 advisories remain reported on 3.10. No exploitability proof claimed; use 3.11.5+. |
| SEC-TRANSFORMERS | transformers on 3.10 | Advisory affects `transformers serve`; app uses `pipeline()` only; 3.11 resolves 5.27.1 (0 advisories); 3.10 remains blocked. |
| SEC-RATE | HTTP rate limiter | Single-process in-memory; token in `localStorage`; loopback tokenless mode intentional local tradeoff. Set `FINAPI_TOKEN` and use TLS reverse proxy for network exposure. |
| SEC-SAST | Medium/low Bandit findings | 60 medium / 210 low informational findings remain outside CI gate; no DAST/fuzzing. Treat model/backup pickle files and SQL identifiers as trusted inputs. |
| QA-1 | Strict mypy coverage | CI gate covers only `rate_limiter.py`, `signal_integrity_gate.py`, `meta_labeler.py`; legacy typing debt remains. |
| ML-CAL | Production calibration | No production-trained/calibrated model or real-data validation; live default fails closed to HOLD. |
| LIVE-FEED | Live exchange feeds | No live Binance WebSocket/REST verification; Yahoo delayed fallback; feed gap behavior unverified. |
| PERF-1 | Batching benchmark | Correctness verified earlier; no controlled before/after timing benchmark. |
| DEP-MIG | Dependency pruning | Unused packages (e.g., lightgbm) still declared; separate reviewed change needed. |
| ROADMAP | Unrelated dirty edit | `M ROADMAP.md` preserved untouched/uncommitted; resolve separately with maintainer. |

Product limitations carried forward: paper trading only; no real orders or real-money path; backtest/paper output is not a profitability claim; empirical VaR/CVaR not worst-case; paper fills do not model order-book depth/queue/borrow; SQLite is single-host; legacy same-bar-close backtests not directly comparable to next-bar-open default without assumptions.

---

## 5. Evidence snapshot (local 2026-12-24; remote CI 2026-12-26/27)

| Check | Python 3.11.15 | Python 3.10.20 |
|:--|:--|:--|
| `pip check` | No broken requirements | No broken requirements |
| Requirements tests | **25 passed in 1.52s** | **25 passed in 1.05s** |
| Import smoke | 20 core modules imported | 20 core modules imported |
| Ruff | All checks passed | All checks passed |
| Compile | exit 0 | exit 0 |
| Full pytest (3 CLI smoke files excluded) | **868 passed, 1 skipped, 35 warnings in 173.39s** | **868 passed, 1 skipped, 4 warnings in 158.64s** |
| Smoke API | **33 passed, 2 skipped, 1 warning in 59.49s** | **33 passed, 2 skipped, 1 warning in 64.28s** |
| Targeted security/auth | **20 passed in 18.48s** | Included in full suite |
| Dependency audit | exit 0; 273 resolved; 0 actionable; **2 blocked no-fix advisories** | exit 0; 277 resolved; 0 actionable; **96 blocked advisories** |

Remote CI evidence:

| Run | Head | Result |
|:--|:--|:--|
| `51947386671` | `40df9f2` | lint, typecheck, compile, security (3.10), test (3.10), smoke-api (3.10) success; `sast` failed on 4 synthetic secret-fixture findings in `api_integration_validation.py`; test/smoke-api/security (`3.11.9`) failed at setup-python (`version '3.11.9' ... not found for Ubuntu 26.04`); docker skipped. |
| `51950191337` | `19e7570` | lint, typecheck, compile, sast, security (3.10/3.11.15), smoke-api (3.10/3.11.15), test (3.10/3.11.15) all success (10 jobs). Docker build, compose start, `/healthz` poll and PostgreSQL backend assertion succeeded; job failed only at teardown (`docker compose down -v` missing `DB_PASSWORD`), fixed in `b20d209`. |
| `52031925650` | `b20d209` | **Completed success** (created 2026-12-27T00:31:44Z, updated 00:45:12Z): all 11 jobs green. `test (3.10)` 868 passed/1 skipped; `test (3.11.15)` 868 passed/1 skipped; `smoke-api (3.10)` and `(3.11.15)` 33 passed/2 skipped each; `security` both green (audit wrapper exit 0, 2 no-fix advisories on 3.11.15 / 96 blocked on 3.10); `sast` green (secret scan clean, 0 files with findings); `docker` job id `160881991668` green: build 00:36:50-00:44:23Z, stack up/healthy, `/healthz` responded, `PostgreSQL backend verified` 00:44:59Z, teardown 00:45:09Z. |
| `52152217662` | `1552a7d` (docs) | **Cancelled/failed `sast`** (2026-12-27T18:26:03Z): documentation wording in `SECURITY_AUDIT.md` triggered a false-positive secret-keyword finding; fixed in `4ed2c76` and re-run below. |
| `52153083074` | `4ed2c76` (docs) | **Completed success** (created 2026-12-27T18:33:07Z, updated 18:43:55Z): all 11 jobs green, including `sast` and `docker` job id `161270117048` (18:37:44-18:43:55Z, build/start/health/backend assertion/`down -v`). PR #21 remains open and draft. |

Additional evidence:
- `pip download` probe: 3.11.4 target fails SoupSieve >=4.1.4 resolution; 3.11.5 target downloads 4.1.6.
- PostgreSQL 12.2 temp verification and synthetic migration defects recorded in `DOCKER_TIMESCALEDB_VERIFICATION.md`.
- YAML parse verified jobs: `compile, docker, lint, sast, security, smoke-api, test, typecheck`; matrices `["3.10", "3.11.15"]`; docker has 5 steps including backend check and teardown env.
- **NOT RUN / NOT EXPLICITLY VERIFIED:** local Docker runtime (remote build/runtime verified in CI), real TimescaleDB extension/hypertables direct validation (CI passed with the TimescaleDB image but has no explicit extension/hypertable assertion), built-image `pip-audit`, live exchange feeds, production ML calibration, controlled PERF-1 benchmark, social preview upload.

Prior historical 2026-12-21 reports mention 24 requirements tests and "0 advisories" on Python 3.11.15; those counts are stale/superseded. Current counts above (25 tests; 2 no-fix advisories on 3.11.15) are authoritative.
