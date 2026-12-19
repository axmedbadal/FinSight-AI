# Remaining Issues - v1.2.0 Engineering Branch

**Last updated:** 2026-12-19
**Branch:** `v1.2.0-engineering` (base `3858115`; `main` untouched)
**Canonical current backlog:** see
[`UPDATED_REMAINING_ISSUES.md`](UPDATED_REMAINING_ISSUES.md).

This file is kept for compatibility with earlier links. The full status matrix
with completed/verified, implemented-not-fully-verified and outstanding risks
is in `UPDATED_REMAINING_ISSUES.md`.

## Current release gates

| Gate | Status |
|:--|:--|
| Commit v1.2.0 changes | Completed locally: 7 code commits (`ec6c4a1..87a7829`) plus documentation commit |
| Push / PR review | Not done; requires maintainer authorization |
| Remote CI (lint, typecheck, compile, test on TimescaleDB, smoke-api, security 3.10/3.11, sast, docker) | Not run for these commits |
| Merge / tag / release | Not done; not authorized; `main` remains `3858115` |
| Local Docker runtime (`compose up` + `/healthz`) | Not run locally (Docker CLI unavailable); CI `docker` job implements build + compose up + `/healthz` poll + teardown but not executed remotely |
| Local PostgreSQL/TimescaleDB E2E | Not run (no local server; tests use SQLite) |
| Python 3.11 install/import/audit | Not run locally (only Python 3.10.7); CI security matrix configured |
| Live exchange feeds / production ML calibration / PERF-1 benchmark | Not verified / not implemented |
| Social preview upload (OSS-1) | Manual action pending |

## Verified local snapshot

- Full suite: **870 passed, 8 warnings in 382.43 s (0:06:22)** (3 CLI smoke
  files excluded, matching CI).
- Targeted marker/auth run: **30 passed in 16.90 s**.
- Ruff passed; compile/compileall exit 0; import smoke 20 modules; mypy gate
  success on 3 modules.
- Bandit high/high exit 0, 0 high findings; secret scan clean (0 findings).
- Dependency audit: exit 0, 277 resolved, 0 actionable, 93 Python-3.10-blocked
  advisories (filelock 44, pillow 42, soupsieve 3, tornado 4).
- PR #20 (52 dependency updates) reviewed and not merged; 14 bumps require
  Python >=3.11. Only pandas/NumPy conditional markers added for 3.11+.

**v1.2.0 is not release-ready** until remote CI is green on both Python floors,
Docker runtime and TimescaleDB verification complete, and maintainer review
authorizes merge/tag/release. Paper trading only; no profitability claim.
