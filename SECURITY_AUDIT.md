# Security Audit - v1.2.0 Engineering Branch

> **Superseding verification note (2026-12-24/27):** This file retains the
> 2026-12-21 snapshot; later remediation changed the SoupSieve marker to fail
> closed on Python 3.11.0-3.11.4, moved the Docker base to Python 3.11.15, and
> re-ran audits/tests. Hardening commits `40df9f2`, `19e7570`, `b20d209` are
> pushed to `origin/v1.2.0-deps-ci-hardening` and draft PR #21 is open against
> `main` (`main` remains `3858115`). Remote CI run `52031925650` on `b20d209`
> completed **success** (2026-12-27T00:45:12Z) across all 11 jobs (lint,
> typecheck, compile, SAST, security/smoke-api/test on 3.10 and 3.11.15, and
> Docker build/compose/health/backend assertion/teardown). Docs-only head
> `4ed2c76` also completed **success** in run `52153083074` (all 11 jobs
> green; PR #21 remains draft). Authoritative
> current results:
> - Python 3.11.15 audit: exit 0, 273 resolved, **2 blocked no-fix advisories**
>   (`pillow 13.0.0` CVE-2026-137940, `lightgbm 4.7.0` CVE-2026-92786), not 0.
> - Python 3.10.20 audit: exit 0, 277 resolved, 0 actionable, 96 blocked.
> - Python 3.11.0-3.11.4 now fail requirements resolution instead of resolving
>   vulnerable SoupSieve 3.0.1; Python 3.10 still resolves blocked SoupSieve 2.10.
> - Full suites: 868 passed, 1 skipped on both; requirements tests 25 passed;
>   smoke-api 33 passed, 2 skipped on both; targeted security/auth 20 passed.
> - Plain PostgreSQL 12.2 checks and migration-script defects are documented in
>   `DOCKER_TIMESCALEDB_VERIFICATION.md`; local Docker remains unavailable
>   (remote CI compose smoke green), and real TimescaleDB extension/hypertable
>   behavior, built-image `pip-audit`, migration fixes, live feeds and
>   production ML calibration remain **NOT VERIFIED / NOT RUN**. Release
>   verdict is **NOT READY FOR RELEASE**. See `SECURITY_REMEDIATION_REPORT.md`,
>   `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19; dependency/CI hardening update 2026-12-21
**Branch:** `v1.2.0-deps-ci-hardening` (from `v1.2.0-engineering` at `99db06b`; `origin/main`/`main` remain `3858115`; original audit on `v1.2.0-engineering`)
**Scope:** Dashboard HTTP/Socket.IO authentication, rate limiting, dashboard
auth flow, SAST, secret scanning, dependency audit, container health probe,
and residual security risk.
**Status:** Superseded by the 2026-12-24 local verification and 2026-12-26/27
remote CI updates in the top note and authoritative reports. The original
audit was verified on the shared Python 3.10.7 environment; the 2026-12-21
hardening snapshot below is retained for history (its "867 passed" and
"0 advisories on 3.11.15" figures are stale). Hardening commits were pushed to
`origin/v1.2.0-deps-ci-hardening`; remote CI run `52031925650` on `b20d209`
is green across all 11 jobs, and docs-only head `4ed2c76` passed run
`52153083074` (all 11 jobs green). Local Docker remains unavailable; local
TimescaleDB is absent and real TimescaleDB extension/hypertable behavior is
not explicitly verified. No merge, tag or release was performed. See
`PYTHON_311_CI_VERIFICATION.md` and the reports above.

---

## 1. Status legend

- **Completed + verified:** locally exercised/tested.
- **Implemented - not fully verified:** code/config present and locally
  checked, but remote CI or a required runtime was unavailable.
- **Partially implemented:** partial coverage with documented gap.
- **Not implemented / outstanding risk:** not done or residual limitation.

---

## 2. Findings and controls

| Control / finding | Status | Evidence and residual risk |
|:--|:--|:--|
| Socket.IO authentication (SEC-1) | Completed + verified locally | `handle_connect` accepts token from auth payload (`token` / `Authorization`), query `?token=`, or `Authorization: Bearer ...` header; compares with `secrets.compare_digest`; tracks authenticated socket IDs under lock and removes on disconnect; unauthenticated `request_data` receives `unauthorized` error. Tokenless local mode only when `FINAPI_TOKEN` is unset, host is loopback and Origin (if present) matches loopback same-origin. |
| HTTP API authentication | Completed + verified locally | `/api/` and `/admin/` require bearer token or valid same-origin loopback dashboard request. Origin/Referer host is parsed and compared exactly (substring `localhost` bypass fixed in earlier pass); loopback bypass disabled when `FINAPI_TOKEN` is set. `/healthz` intentionally public and returns only `{"status":"ok"}`. |
| HTTP rate limiting (SEC-2) | Completed + verified locally | In-process thread-safe sliding-window limiter per client key (`remote_addr`), checked before token auth on `/api/` and `/admin/`; default 600 requests / 60 s; overridable via `FINAPI_RATE_LIMIT` / `FINAPI_RATE_WINDOW_SECONDS`; responds 429 with `Retry-After`. **Limit:** single-process memory only, no shared state across workers, does not trust `X-Forwarded-For`; use a TLS reverse proxy with its own limits for any networked deployment. |
| Dashboard token handling | Partially implemented (accepted local-tool tradeoff) | Dashboard bootstraps token from `?token=` into `localStorage` and attaches bearer/Socket.IO auth. Residual risk: same-origin scripts can read `localStorage`; token survives reload until cleared. Set `FINAPI_TOKEN` for any non-loopback exposure and use a hardened reverse proxy; this is not a multi-tenant hardened service. |
| SAST - Bandit high-severity/high-confidence (SEC-3) | Completed + verified locally | Command: `bandit -r . -x ./tests,./.git,./backup,./models,./data,./data_backups,./logs,./output,./reports,./docs,./.mypy_cache,./.ruff_cache,./.pytest_cache,./.venv,./venv -lll -iii -q` -> exit 0, **0 high findings**. Five high findings fixed: MD5 checksum hashes in `api_integration_validation.py`, `error_handling/recovery/data_recovery.py` (two) and `news_analyzer.py` marked `usedforsecurity=False`; Jinja2 environment in `report_writer.py` uses `autoescape=True`. |
| Broader Bandit scan | Partially implemented (informational) | A medium-severity scan (`-ll -ii`) reports 0 high, **60 medium, 210 low** findings (pickle/torch.load trust boundaries, string-built SQL table/column expressions, `urllib`, bind-all-interfaces, Hugging Face downloads without revision pinning, hardcoded `/tmp` in tests). Not CI-gated; no full remediation or DAST/fuzzing was performed. Treat model/backup files and SQL table identifiers as trusted inputs; pin model revisions before untrusted downloads. |
| Secret scanning (SEC-3) | Completed + verified locally | `detect-secrets scan` over tracked files plus new source/docs (321 files; bundled `socket.io.min.js` and ignored artifact directories excluded) with narrow documented test/placeholder/DB-URL line exclusions, validated by `scripts/check_secrets_scan.py`: **clean, 0 findings**. CI `sast` job runs the same gate and uploads JSON with `actions/upload-artifact@v7`. |
| Dependency audit | Completed + verified locally in clean Python 3.10.20 and 3.11.15 venvs | `python scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt --json ...` -> exit 0 on both. Python 3.11.15: 273 resolved dependencies, **2 non-actionable no-fix advisories** (`pillow 13.0.0` CVE-2026-137940, `lightgbm 4.7.0` CVE-2026-92786; the earlier snapshot incorrectly said 0). Python 3.10.20: 277 resolved dependencies, 0 actionable advisories, **96 blocked advisories** (`filelock 4.1.0` 44, `pillow 12.3.0` 43, `soupsieve 2.10` 3, `tornado 6.5.10` 4, `transformers 5.20.2` 1, `lightgbm 4.7.0` 1). Patched releases require Python >=3.11 (soupsieve >=3.11.5). The marker lines install patched floors (`pillow>=13.0.0`, `filelock>=4.3.0` in `requirements.txt`; `soupsieve>=4.1.4,<5.0.0` gated on `python_full_version >= "3.11"`; `tornado>=6.6.2` in `requirements-dev.txt`) on supported 3.11.5+ interpreters; 3.11.0-3.11.4 fail requirements resolution fail-closed. Python 3.10 advisories remain a documented limitation: the 3.10 run reports 0 *actionable* because no patched release supports 3.10 (`transformers 5.25.0` requires `>=3.11`; `lightgbm` CVE-2026-92786 and `pillow` CVE-2026-137940 have no patched release). Use Python 3.11.5+ for patched dependencies. |
| PR #20 dependency review | Completed + verified (review); PR not merged | 14 of 52 target floors require Python >=3.11: 12 unmarked updates would break the 3.10 floor (`accelerate`, `black`, `matplotlib`, `numpy`, `pandas`, `pre-commit`, `scikit-learn`, `scipy`, `shap`, `torch`, `transformers`, `websockets`), while `filelock` and `soupsieve` are marker-gated (`soupsieve` marker corrected to `python_full_version >= "3.11.5"`). The 38 metadata-compatible updates were not merged to avoid unverified major upgrades. Full assessment in `DEPENDENCY_COMPATIBILITY_REPORT.md`. |
| Socket.IO test-client compatibility | Completed + verified locally | Fresh install resolved `Flask-SocketIO 5.7.3` / `python-socketio 5.20.0`, where a rejected handshake returns a disconnected test client instead of raising `ConnectionRefusedError`. Server rejection is unchanged (warning logged, `is_connected() is False`). `tests/unit/test_security_hardening.py` now uses `_assert_socket_connect_rejected()` to accept both behaviors and assert the client is disconnected and `get_received()` raises `not connected`; targeted 13 passed on 3.11.15 and full suites pass on both 3.10.20 and 3.11.15. |
| Docker healthcheck regression | Completed + verified locally | SEC-1 made the old healthcheck URL (`/api/monitoring/components/status`) require auth, causing unhealthy containers. Added minimal unauthenticated `GET /healthz` (no portfolio, signal or config data), changed `Dockerfile` healthcheck to it with timeout=3, updated `DEPLOYMENT.md`, added regression test `test_healthz_is_unauthenticated_and_minimal`. Container runtime itself remains **NOT RUN** locally (Docker unavailable). |
| CI SAST/security scan jobs | Completed + verified remotely | Jobs in `.github/workflows/ci.yml`; remote CI runs `52031925650` (code head `b20d209`) and `52153083074` (docs-only head `4ed2c76`) green (`sast`: Bandit high/high clean, detect-secrets scan clean; `security (3.10)` and `security (3.11.15)` green). |
| Repository hygiene | Completed + verified (existing) | `.env` ignored; no credentials tracked; token prefix not logged; private vulnerability reporting documented in `SECURITY.md`. Secret scan clean on tracked/new files. |

---

## 3. Verification evidence

- `tests/unit/test_security_hardening.py`: **13 passed** in targeted run
  (rate limiter, Socket.IO auth payload/query/header, tokenless local policy,
  broadcast to multiple clients, market-data throttle, alert payload,
  unauthorized `request_data`).
- `tests/unit/test_monitoring_auth.py` + `tests/test_requirements_parse.py`:
  **30 passed in 16.90 s** (includes `/healthz` unauthenticated minimal test,
  API auth/origin bypass regressions, marker tests).
- Full suite (historical shared Python 3.10.7 environment):
  **870 passed, 8 warnings in 382.43 s (0:06:22)** (3 CLI smoke files
  excluded).
- Clean Python 3.11.15 venv (275 packages): `pip check` clean; import smoke
  **20 core modules**; compile/`py_compile` exit 0; Ruff all checks passed;
  requirements tests **24 passed**; targeted `test_security_hardening.py`
  **13 passed**; full suite **867 passed, 1 skipped, 35 warnings in 138.38 s
  (0:02:18)** (same exclusions; skip is optional Playwright module).
- Clean Python 3.10.20 venv (279 packages): `pip check` clean; import smoke
  **20 core modules**; compile/`py_compile` exit 0; Ruff all checks passed;
  requirements tests **24 passed**; full suite **867 passed, 1 skipped, 4
  warnings in 175.96 s (0:02:55)** (same exclusions; same optional Playwright
  skip).
- Bandit high/high: exit 0, 0 high findings. Broader medium/low scan:
  informational 60 medium / 210 low.
- detect-secrets + `scripts/check_secrets_scan.py`: clean (0 files with
  findings; 321 files scanned).
- Dependency audit (updated): Python 3.11.15 exit 0, 273 resolved,
  **2 non-actionable no-fix advisories** (`pillow 13.0.0` CVE-2026-137940,
  `lightgbm 4.7.0` CVE-2026-92786), confirmed by remote CI `security (3.11.15)`;
  Python 3.10.20 exit 0, 277 resolved, 0 actionable, 96 blocked advisories
  (`security (3.10)` also reports the blocked set). Audit counts above are the
  retained 2026-12-21 snapshot; current counts are 868 passed/1 skipped full
  suite, 25 requirements tests, 33 passed/2 skipped smoke-api, 20 targeted
  security/auth on both interpreters (updated 2026-12-24/27).

---

## 4. Still open / not verified

1. Remote CI `test` (3.10 + 3.11.15 with TimescaleDB service), `security`
   (3.10 + 3.11.15), `sast`, `smoke-api` and `docker` jobs ran and passed in
   run `52031925650` on `b20d209`; the remaining open investigation is real
   TimescaleDB extension/hypertable behavior, which CI does not explicitly
   assert.
2. Python 3.11.0-3.11.4 cannot install patched `soupsieve>=4.1.4` (it requires
   Python >=3.11.5) and now fails requirements resolution fail-closed;
   Python 3.10 cannot install patched
   pillow/soupsieve/filelock/tornado/transformers floors and still reports 96
   blocked advisories (including no-fix `lightgbm` CVE-2026-92786 and one
   pillow advisory). Use supported Python 3.11.5+ for patched dependencies;
   local 3.11.15 audit reports 2 no-fix advisories (`pillow` CVE-2026-137940,
   `lightgbm` CVE-2026-92786).
3. Local Docker build/runtime and Dockerfile `HEALTHCHECK` execution remain
   unverified locally (`docker` unavailable); remote CI compose smoke
   (build/start/`/healthz`/backend assertion/teardown) is green in run
   `52031925650`, and built-image `pip-audit` is still not run.
4. Rate limiter is not a distributed edge control; dashboard token in
   `localStorage` is acceptable only for local research use. Set
   `FINAPI_TOKEN` for any network exposure.
5. Medium/low Bandit findings and absence of DAST/fuzzing remain open
   hardening backlog (not release blockers for the documented threat model,
   but maintainer decision required).
6. Untrained/uncalibrated ML artifacts are rejected by the live gate; do not
   treat model/backup pickle files as untrusted external input.

**Security assessment:** No known locally reproducible high-severity security
bypass remains in the audited scope. Local SAST, secret scan, dependency audit
and full test suite pass in clean Python 3.10.20 and 3.11.15 environments, and
remote CI run `52031925650` (and docs-only run `52153083074`) is green across all 11 jobs including `sast`,
`security`, `test`, `smoke-api` and Docker compose smoke. Python 3.11.15
reports **2 non-actionable no-fix advisories** (`pillow` CVE-2026-137940,
`lightgbm` CVE-2026-92786), not 0, while Python 3.10.20 retains 96 blocked
advisories with no installable fix on that interpreter (and 3.11.0-3.11.4
cannot install patched SoupSieve and fail resolution fail-closed). This is
**not** a production security certification; v1.2.0 should not be released
until real TimescaleDB extension/hypertable checks, migration-script fixes,
built-image `pip-audit`, liveness-only healthcheck/silent-fallback decision,
live-feed/production ML verification and residual advisory acceptance complete,
and maintainer review authorizes merge/tag/release.
