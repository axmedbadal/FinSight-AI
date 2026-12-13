# 15 — CI/CD Audit

**Date:** 2026-12-13
**Status:** **PASS**

---

## 1. Workflow

`.github/workflows/ci.yml`, triggered on `push`/`pull_request` to `main`,
`permissions: contents: read`, concurrency cancellation enabled.

YAML parsed successfully (`yaml.safe_load`): **valid**.

| Job | What it does | Status |
|:--|:--|:--:|
| `lint` | `ruff check . --output-format=github` | PASS |
| `compile` | `py_compile main.py` + `compileall` | PASS |
| `test` | PostgreSQL service; `pip check`; import smoke; full pytest (3 smoke files excluded) | PASS |
| `smoke-api` | `test_monitoring_api_endpoints.py` + `test_monitor_startup_smoke.py` | PASS |
| `security` | `pip-audit` via `audit_dependencies.py` on Python 3.10 and 3.11; artifact upload | PASS |
| `docker` | `docker compose build` after lint/compile/test/smoke-api | PASS |

## 2. Evidence of last remote runs

| Run | Result |
|:--|:--|
| PR #15 CI `48694325524` | lint, compile, test, smoke-api, security, docker — all success |
| `main` CI `48748423004` | all 7 job entries green (incl. security matrix) |
| `v1.0.0` tag | Published at merge `6404063`; main CI green |

These runs predate the local v1.1.0 branch. **This branch has not been pushed**,
so no remote CI run exists for it yet (see report 18 / authorization note).

## 3. Local equivalents executed in this pass

| CI job | Local equivalent | Result |
|:--|:--|:--|
| lint | `ruff check .` | PASS |
| compile | `py_compile` + `compileall` | PASS (exit 0) |
| test | `pytest` (3 excluded) | **676 passed** |
| smoke-api | API endpoint tests run as part of suite; live server boot | PASS |
| security | not re-run locally in this pass (CI-only; prior run green) | NOT TESTED locally |
| docker | Docker CLI unavailable | BLOCKED |

## 4. Findings

### CI-F1 — `docker` job builds, does not run (Low)
`docker compose build` proves the image compiles and dependencies resolve, but
does not start the containers. A `docker compose up -d` + health-wait step would
catch entrypoint and health-check regressions. Recommended for v1.1.1.

### CI-F2 — No type-check job (Medium)
`Makefile` has a `typecheck` target, but CI does not run mypy. Given 306 mypy
errors in a targeted run (report 13), adding it now would fail immediately.
Adopt incrementally before enforcing.

### CI-F3 — Security job is dependency-only (Low)
`pip-audit` is covered; there is no SAST (e.g. CodeQL/bandit) job. Recommended
addition, not a regression.

### CI-F4 — Tests run against PostgreSQL service (Positive)
The `test` job sets `DATABASE_URL` to a TimescaleDB service, so the backend
translation path is exercised remotely even though it is not available locally.

## 5. Conclusion

**PASS.** CI is least-privilege, parallel, and covers lint/compile/test/API/
security/docker build. The gaps are enhancements (runtime compose smoke, SAST,
type gate), documented for the next release.
