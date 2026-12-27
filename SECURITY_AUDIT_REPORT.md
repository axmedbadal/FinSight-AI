# Security Audit Report - v1.2.0

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot summary; the canonical detailed audit is `SECURITY_AUDIT.md` plus `SECURITY_REMEDIATION_REPORT.md`. Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed; draft PR #21 is open against `main`; remote CI run `52031925650` completed **success** across all 11 jobs (including SAST/security on 3.10 + 3.11.15 and Docker compose smoke). Release verdict remains **NOT READY FOR RELEASE**; see `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`. Note: corrected 3.11.15 audit has 2 non-actionable no-fix advisories (`pillow` CVE-2026-137940, `lightgbm` CVE-2026-92786), not 0.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (base `3858115`; code commits
`ec6c4a1..87a7829`; committed locally, not pushed/released)
**Current detailed audit:** see [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md).

This report is kept for compatibility with earlier links and summarizes the
current v1.2.0 security state. The canonical detailed findings, status
categories and commands are in `SECURITY_AUDIT.md`.

## 1. Implemented and verified locally

- **SEC-1 Socket.IO auth:** token accepted via auth payload/query/header and
  compared with `secrets.compare_digest`; authenticated socket IDs tracked and
  removed on disconnect; unauthenticated sensitive events receive
  `unauthorized`. Tokenless local mode only when `FINAPI_TOKEN` is unset, host
  is loopback and Origin matches loopback same-origin.
- **SEC-2 HTTP rate limit:** thread-safe in-process per-client sliding window
  on `/api/` and `/admin/` applied before auth; 429 + `Retry-After`; env
  overrides `FINAPI_RATE_LIMIT` / `FINAPI_RATE_WINDOW_SECONDS`.
- **Dashboard API auth:** exact loopback Origin/Referer matching (substring
  bypass removed), bearer token on `/api/` and `/admin/`, no token-prefix
  logging; loopback bypass disabled when `FINAPI_TOKEN` set.
- **Health probe:** minimal unauthenticated `GET /healthz` returning
  `{"status":"ok"}` outside authenticated namespaces; Docker healthcheck fixed
  and regression-tested after SEC-1 would have made containers unhealthy.
- **SEC-3 SAST:** Bandit high severity/high confidence exit 0, 0 high findings;
  five high findings fixed (non-cryptographic MD5 marked `usedforsecurity=False`
  in `api_integration_validation.py`, `data_recovery.py` (2), `news_analyzer.py`;
  Jinja2 `autoescape=True` in `report_writer.py`).
- **SEC-3 secrets:** detect-secrets scan of 321 tracked/new project files with
  documented narrow exclusions; `scripts/check_secrets_scan.py` reports clean
  (0 findings). CI `sast` job runs the gate and uploads the report via
  `actions/upload-artifact@v7`.
- **Dependency audit:** local Python 3.10.7 audit after marker edits exits 0:
  277 resolved dependencies, 0 actionable advisories, 93 Python-3.10-blocked
  advisories (filelock 4.1.0: 44, pillow 12.3.0: 42, soupsieve 2.10: 3,
  tornado 6.5.10: 4). Patched transitive floors are marker-enabled on Python
  3.11+; PR #20 not merged because 14 of 52 bumps require Python >=3.11.

## 2. Verification evidence

- `tests/unit/test_security_hardening.py`: 13 passed targeted (in full suite).
- `tests/unit/test_monitoring_auth.py` + `tests/test_requirements_parse.py`:
  30 passed in 16.90 s targeted.
- Full suite: **870 passed, 8 warnings in 382.43 s (0:06:22)**.
- Bandit high/high: exit 0, 0 high findings; broader scan reports 60 medium /
  210 low findings (conditional on trusted trusted model/backup/SQL inputs; not
  CI-gated).
- detect-secrets + check script: clean (0 findings).
- Dependency audit: exit 0, 277 resolved, 0 actionable, 93 blocked.

## 3. Remaining security limitations

- Remote CI `sast` and `security` (3.10 and 3.11) jobs have not run for these
  commits; Python 3.11 audit/install not executed locally.
- Docker runtime and container healthcheck not verified locally (Docker CLI
  unavailable); CI platform does not replace runtime verification.
- Rate limiter is single-process in-memory; not a public-edge DoS control.
- Dashboard token lives in browser `localStorage`; use `FINAPI_TOKEN` and a
  hardened TLS reverse proxy for any non-loopback exposure.
- Medium/low Bandit findings (pickle/torch.load trust boundaries, string-built
  SQL identifiers, urllib, bind-all-interfaces, unpinned Hugging Face downloads,
  `/tmp` in tests) remain backlog; no DAST/fuzzing was run.
- No trained/calibrated production ML model; untrained predictions fail closed.
