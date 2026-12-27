# Remaining Issues - v1.2.0 Engineering Branch

> **Superseded snapshot notice (updated 2026-12-27):** This compatibility file
> keeps the earlier snapshot text below. The current authoritative backlog is
> `UPDATED_REMAINING_ISSUES.md`. Release verdict is **NOT READY FOR RELEASE**.
> Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed to
> `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main`;
> remote CI run `52031925650` on `b20d209` completed **success** across all 11
> jobs (including Docker compose smoke and teardown). Verified counts and
> remaining blockers are in `V1_2_0_RELEASE_BLOCKER_REPORT.md`,
> `SECURITY_REMEDIATION_REPORT.md` and `DOCKER_TIMESCALEDB_VERIFICATION.md`.

**Last updated:** 2026-12-21 (dependency/CI hardening)
**Branch:** `v1.2.0-deps-ci-hardening` (created from `v1.2.0-engineering` at `99db06b`; `origin/main` and `main` remain `3858115`)
**Canonical current backlog:** see [`UPDATED_REMAINING_ISSUES.md`](UPDATED_REMAINING_ISSUES.md).

This file is kept for compatibility with earlier links. The full status matrix
with completed/verified, implemented-not-fully-verified and outstanding risks
is in `UPDATED_REMAINING_ISSUES.md`; exact hardening evidence is in
`PYTHON_311_CI_VERIFICATION.md` and `DEPENDENCY_COMPATIBILITY_REPORT.md`.

## Current release gates

| Gate | Status |
|:--|:--|
| Commit v1.2.0 changes | Completed locally: 8 prior commits on `v1.2.0-engineering` plus the dependency/CI hardening commit on `v1.2.0-deps-ci-hardening` (see `git log`) |
| Push / PR review | Not done; requires maintainer authorization |
| Remote CI (lint, typecheck, compile, test 3.10 + 3.11.9 on TimescaleDB, smoke-api, security 3.10 + 3.11.9, sast, docker) | Not run for these commits; test job now has a `3.10`/`3.11.9` matrix |
| Merge / tag / release | Not done; not authorized; `main` remains `3858115` |
| Local Docker runtime (`compose up` + `/healthz`) | **NOT RUN** locally (Docker CLI unavailable); CI `docker` job not executed remotely |
| Local PostgreSQL/TimescaleDB E2E | **NOT RUN** locally (no local server; tests use SQLite); CI test service configured |
| Python 3.11.15 clean-env verification | **Completed locally**: 275 packages installed; `pip check` clean; import smoke 20 modules; compile; Ruff; requirements tests 24 passed; full suite **867 passed, 1 skipped**; audit exit 0, 0 advisories |
| Python 3.10.20 clean-env verification | **Completed locally**: 279 packages installed; `pip check` clean; import smoke 20 modules; compile; Ruff; requirements tests 24 passed; full suite **867 passed, 1 skipped**; audit exit 0, 0 actionable, **96 blocked advisories** (filelock 44, pillow 43, soupsieve 3, tornado 4, transformers 1, lightgbm 1) |
| Python 3.10 / 3.11.0-3.11.4 dependency advisories | Residual limitation: patched `filelock`/`pillow`/`soupsieve`/`tornado`/`transformers` floors require Python >=3.11 (soupsieve >=3.11.5); `lightgbm` CVE-2026-92786 and one `pillow` advisory have no patched release |
| Live exchange feeds / production ML calibration / PERF-1 benchmark | Not verified / not implemented |
| Social preview upload (OSS-1) | Manual action pending |
| Unrelated `ROADMAP.md` edit (`ioe` prefix) | **Preserved untouched and uncommitted**; intentionally excluded from hardening commit |

## Verified local snapshot (2026-12-21, clean environments)

- Python 3.11.15 full suite: **867 passed, 1 skipped, 35 warnings in 138.38s**
  (3 CLI smoke files excluded; skip is optional Playwright browser module).
- Python 3.10.20 full suite: **867 passed, 1 skipped, 4 warnings in 175.96s**
  (same exclusions/skip).
- Requirements regression tests: **24 passed** on both interpreters.
- Ruff `All checks passed!`; `py_compile` / `compileall` exit 0; import smoke
  20 core modules on both.
- Dependency audit: Python 3.11.15 exit 0, 273 resolved, 0 advisories;
  Python 3.10.20 exit 0, 277 resolved, 0 actionable, 96 blocked advisories.
- SoupSieve marker corrected to
  `soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11.5"` (floor 4.1.4
  preserved). PEP 508 `python_version` is only `3.11` on 3.11.x, so
  `python_full_version` is required for the patch boundary.
- PR #20 (52 dependency updates) reviewed and **not merged**; 12 unmarked
  target floors require Python >=3.11 and would break 3.10. Full classification
  in `DEPENDENCY_COMPATIBILITY_REPORT.md`.

**v1.2.0 is not release-ready** until remote CI is green on both Python floors
(including test matrix 3.10/3.11.9, security 3.10/3.11.9, SAST and Docker
runtime), TimescaleDB E2E completes, and maintainer review authorizes merge,
tag and release. Paper trading only; no profitability claim.
