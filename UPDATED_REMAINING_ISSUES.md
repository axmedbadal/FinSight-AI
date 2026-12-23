# Updated Remaining Issues - v1.2.0 Engineering Branch

**Last updated:** 2026-12-24 (dependency/CI/Docker-TimescaleDB verification pass; local EAT timestamps)
**Branch:** `v1.2.0-deps-ci-hardening` (created from `v1.2.0-engineering` at `99db06b`; local branch extends prior hardening commit `870fb79`; `origin/main` and `main` remain `3858115`; `main` untouched)
**Status:** Local verification and hardening changes committed locally on `v1.2.0-deps-ci-hardening` (see `git log`). Not pushed, no PR, no merge, no tag, no release, no remote CI run. Latest published release remains `v1.1.0`.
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
| Commit local hardening changes | Completed locally | `requirements.txt` SoupSieve fail-closed guard, requirements tests, `Dockerfile` base `3.11.9-slim`, CI `smoke-api` 3.10+3.11.9 matrix and Docker PG backend assertion, new reports, updated docs. |
| Push branch / PR review | Not implemented / blocked | Not authorized; requires maintainer approval. Do not modify `main` directly. PR #19 and PR #20 untouched. |
| Remote CI on pushed commit | Not implemented / blocked | Not run for v1.2.0; configured jobs: `lint`, `typecheck`, `compile`, `test` (3.10 + 3.11.9 with TimescaleDB service), `smoke-api` (3.10 + 3.11.9), `security` (3.10 + 3.11.9), `sast`, `docker`. YAML parses locally; none executed on GitHub Actions. Exact Python 3.11.9 not run locally (local clean venv 3.11.15). |
| Merge and tag `v1.2.0` / GitHub release | Not implemented / blocked | Requires green remote CI and explicit maintainer authorization. |
| Local Docker runtime (`compose up` + `/healthz` + backend assertion) | **NOT RUN** | Docker/Podman/Desktop absent, no WSL distro. CI `docker` job implements build/up/health/backend assertion/teardown; not executed anywhere yet. |
| Real TimescaleDB extension / hypertables | **NOT RUN** | No TimescaleDB extension locally; only plain PostgreSQL 12.2 verified. `create_hypertable` failed on plain PG and errors were caught, so hypertables remain unverified. |
| Plain PostgreSQL connectivity and schema | **Completed locally** | Temp isolated PostgreSQL 12.2 cluster on loopback 55432, trust auth; sync psycopg2 wrapper, asyncpg pool, 6-table schema init, `/api/monitoring/summary` 200, `/healthz` 200, SQLite fallback all verified. Temp server stopped before commit. |
| SQLite migration scripts | **FAILED VALIDATION / blocker** | Controlled synthetic tests: `migrate_to_timescaledb.py` does not insert source rows (target `alerts=0`, `signal_performance=0`, only 100 benchmark metrics) and exits 0; `migrate_to_postgres.py` silently SKIPs `alerts` (TEXT id vs SERIAL) and `signal_performance` (int vs boolean) and exits 0 "COMPLETE"; both lack argument parsing (`--help` executes migration). Not production-ready. |
| Python 3.11.15 clean-env verification | **Completed locally** | `pip check` clean; import smoke 20 modules; compile; Ruff; requirements tests **25 passed**; full suite **868 passed, 1 skipped, 35 warnings in 173.39s**; smoke-api **33 passed, 2 skipped** (59.49s); targeted security/auth **20 passed**; audit exit 0, 273 resolved, **2 blocked no-fix advisories** (`pillow` CVE-2026-137940, `lightgbm` CVE-2026-92786). |
| Python 3.10.20 clean-env verification | **Completed locally** | `pip check` clean; import smoke 20 modules; compile; Ruff; requirements tests **25 passed**; full suite **868 passed, 1 skipped, 4 warnings in 158.64s**; smoke-api **33 passed, 2 skipped** (64.28s); audit exit 0, 277 resolved, 0 actionable, **96 blocked advisories**. |
| Python 3.11.0-3.11.4 dependency resolution | **Blocked intentionally (fail-closed)** | `soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11"` is selected on all 3.11.x; pip resolution fails on 3.11.0-3.11.4 because 4.x requires >=3.11.5. Verified pip probe: 3.11.4 fails, 3.11.5 downloads 4.1.6. |
| Health check DB readiness | Open risk | `/healthz` is liveness-only (`{"status":"ok"}`); does not verify DB. App silently falls back to SQLite if PostgreSQL connection fails. Compose has `pg_isready` dependency; new CI assertion not yet run. |
| Social preview upload (OSS-1) | Not implemented | Manual GitHub Settings action pending. |
| Unrelated `ROADMAP.md` edit (`ioe` prefix) | Preserved / open | Left untouched and uncommitted; excluded from all hardening commits. |

Release rule: release only after remote CI is green on both Python floors, Docker runtime and real TimescaleDB checks complete, migration defects are fixed or explicitly de-scoped, residual advisories are accepted by maintainer, and merge/tag/release are authorized.

---

## 2. Completed + verified in this pass / branch

| Area | Change / result | Evidence |
|:--|:--|:--|
| Safety guard for SoupSieve prefix range | `requirements.txt` line changed to `soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11"`; 3.11.0-3.11.4 now fail resolution instead of resolving vulnerable 3.0.1; 3.10 unaffected/blocked; 3.11.5+ gets 4.1.6 | `SECURITY_REMEDIATION_REPORT.md`, pip download probes, `tests/test_requirements_parse.py` (25 passed both) |
| Requirements regression tests | Added 3.11.4 no-duplicate marker case; updated SoupSieve test to assert fail-closed selection on 3.11.0/3.11.4 and floor >=4.1.4; rejects 3.0.1 | `tests/test_requirements_parse.py` |
| Docker base upgrade | `Dockerfile` base changed `python:3.10-slim` -> `python:3.11.9-slim`; image installs runtime `requirements.txt` only | `Dockerfile` (not built locally) |
| CI smoke coverage | `smoke-api` matrix `["3.10","3.11.9"]` with `pip check` before smoke tests | `.github/workflows/ci.yml`, YAML parse jobs/matrix verified |
| CI Docker backend assertion | Added `Verify PostgreSQL backend connectivity` step after `/healthz` poll: asserts `get_backend_name() == "timescaledb"` and `SELECT 1` | `.github/workflows/ci.yml` (not executed) |
| PostgreSQL sync/async/fallback | Verified temp PG12.2: `_Psycopg2Wrapper`, 6 app tables, asyncpg pool CRUD, hypertable failure graceful, bad URL -> SQLite fallback + backend name `sqlite` | `DOCKER_TIMESCALEDB_VERIFICATION.md` |
| Local test runs | Both Python full suites 868 passed/1 skipped (excluding 3 CLI smoke files); smoke-api 33 passed/2 skipped on both; targeted security/auth 20 passed; requirements 25 passed; pip check/import smoke/compile/Ruff pass both | `V1_2_0_RELEASE_BLOCKER_REPORT.md` |
| Audit reporting corrections | 3.11.15 audit was incorrectly recorded as 0 advisories in prior docs; actual is 2 no-fix advisories (plus 0 actionable); 3.10 is 96 blocked advisories; both audits exit 0 with reports printed | `SECURITY_REMEDIATION_REPORT.md`, `audit311_final.json`/`audit310_final.json` (temp evidence) |
| Prior hardening retained | Socket.IO auth/rate limit, `/healthz`, marker-gated pandas/NumPy/pillow/filelock/tornado, Socket.IO test-client compatibility, SAST/secret scan, fail-closed trading behavior | Earlier commits/reports and full suite rerun |

Earlier v1.1.0 fixes and 7 prior v1.2.0 code commits remain in baseline and passed the full suite.

---

## 3. Blocking issues / not verified

| # | Issue | Status / risk |
|:--|:--|:--|
| B1 | Docker build/compose runtime | **NOT RUN**; Docker unavailable locally, no remote CI. Healthcheck/backend assertion steps unexecuted. |
| B2 | Real TimescaleDB extension and hypertable conversion | **NOT RUN**; only plain PostgreSQL 12.2. `_create_hypertables` catches errors at debug; plain PG did not create hypertables (`relkind='r'`). Timescale image `latest-pg16` floating tag; compose DB healthcheck not run. |
| B3 | Migration scripts unsafe/incomplete | `migrate_to_timescaledb.py` never inserts source rows but exits 0; `migrate_to_postgres.py` skips `alerts`/`signal_performance` type mismatches and exits 0 `COMPLETE`; no argparse (`--help` executes); target schema diverges from app. Must fix before claiming migration support. |
| B4 | Remote CI | None of 8 jobs run for these commits; branch not pushed. |
| B5 | Residual dependency advisories | 3.11.15: 2 no-fix advisories (`pillow 13.0.0` CVE-2026-137940; `lightgbm 4.7.0` CVE-2026-92786) - reported but no fix exists. 3.10.20: 96 blocked advisories (filelock 44, pillow 43, soupsieve 3, tornado 4, transformers 1, lightgbm 1). 3.11.0-3.11.4 fail resolution intentionally. No vulnerability suppression added. |
| B6 | `/healthz` liveness only / silent fallback | `/healthz` does not verify DB; app logs warning and falls back to SQLite if PG unavailable (`_pg_fellback=True`, backend reported `sqlite`). A container can be 200 healthy on SQLite. Need explicit readiness probe or documented acceptance. |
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

## 5. Evidence snapshot (2026-12-24 local session)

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

Additional evidence:
- `pip download` probe: 3.11.4 target fails SoupSieve >=4.1.4 resolution; 3.11.5 target downloads 4.1.6.
- PostgreSQL 12.2 temp verification and synthetic migration defects recorded in `DOCKER_TIMESCALEDB_VERIFICATION.md`.
- YAML parse verified jobs: `compile, docker, lint, sast, security, smoke-api, test, typecheck`; smoke matrix `["3.10","3.11.9"]`; docker has 5 steps including backend check.
- **NOT RUN:** Docker build/compose runtime/healthcheck, real TimescaleDB extension/hypertables, remote CI, exact Python 3.11.9 local run, live exchange feeds, production ML calibration, controlled PERF-1 benchmark, social preview upload.

Prior historical 2026-12-21 reports mention 24 requirements tests and "0 advisories" on Python 3.11.15; those counts are stale/superseded. Current counts above (25 tests; 2 no-fix advisories on 3.11.15) are authoritative.
