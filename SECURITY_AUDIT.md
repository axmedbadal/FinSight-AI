# Security Audit - v1.2.0 Engineering Branch

> **Superseding verification note (2026-12-24):** This file retains the
> 2026-12-21 snapshot; later remediation changed the SoupSieve marker to fail
> closed on Python 3.11.0-3.11.4, moved the Docker base to Python 3.11.9, and
> re-ran audits/tests. Authoritative current results:
> - Python 3.11.15 audit: exit 0, 273 resolved, **2 blocked no-fix advisories**
>   (`pillow 13.0.0` CVE-2026-137940, `lightgbm 4.7.0` CVE-2026-92786), not 0.
> - Python 3.10.20 audit: exit 0, 277 resolved, 0 actionable, 96 blocked.
> - Python 3.11.0-3.11.4 now fail requirements resolution instead of resolving
>   vulnerable SoupSieve 3.0.1; Python 3.10 still resolves blocked SoupSieve 2.10.
> - Full suites: 868 passed, 1 skipped on both; requirements tests 25 passed;
>   smoke-api 33 passed, 2 skipped on both; targeted security/auth 20 passed.
> - Plain PostgreSQL 12.2 checks and migration-script defects are documented in
>   `DOCKER_TIMESCALEDB_VERIFICATION.md`; Docker/TimescaleDB/remote CI remain
>   **NOT RUN**. See `SECURITY_REMEDIATION_REPORT.md` and
>   `V1_2_0_RELEASE_BLOCKER_REPORT.md`.

**Date:** 2026-12-19; dependency/CI hardening update 2026-12-21
**Branch:** `v1.2.0-deps-ci-hardening` (from `v1.2.0-engineering` at `99db06b`; `origin/main`/`main` remain `3858115`; original audit on `v1.2.0-engineering`)
**Scope:** Dashboard HTTP/Socket.IO authentication, rate limiting, dashboard
auth flow, SAST, secret scanning, dependency audit, container health probe,
and residual security risk.
**Status:** Original audit verified on the shared Python 3.10.7 environment.
The 2026-12-21 hardening pass re-verified clean Python 3.10.20 and 3.11.15
venvs (full pytest 867 passed, 1 skipped on each; `pip check`, import smoke,
compile, Ruff, requirements tests pass; dependency audit exit 0 with 0
advisories on 3.11.15 and 96 Python-3.10-blocked advisories). Remote CI
`test`, `sast`, `security` and `docker` jobs have not run for these commits;
Docker and local TimescaleDB are **NOT RUN**. No release/push was performed.
See `PYTHON_311_CI_VERIFICATION.md`.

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
| Dependency audit | Completed + verified locally in clean Python 3.10.20 and 3.11.15 venvs | `python scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt --json ...` -> exit 0 on both. Python 3.11.15: 273 resolved dependencies, 0 advisories. Python 3.10.20: 277 resolved dependencies, 0 actionable advisories, **96 blocked advisories** (`filelock 4.1.0` 44, `pillow 12.3.0` 43, `soupsieve 2.10` 3, `tornado 6.5.10` 4, `transformers 5.20.2` 1, `lightgbm 4.7.0` 1). Patched releases require Python >=3.11 (soupsieve >=3.11.5). The marker lines install patched floors (`pillow>=13.0.0`, `filelock>=4.3.0` in `requirements.txt`; `soupsieve>=4.1.4` gated on `python_full_version >= "3.11.5"`; `tornado>=6.6.2` in `requirements-dev.txt`) on supported 3.11.5+ interpreters. Python 3.11.0–3.11.4 cannot install patched soupsieve; BeautifulSoup4 resolves soupsieve 3.0.1 there, which predates the 3.0.2 fixes. Python 3.10 advisories remain a documented limitation: the 3.10 run reports 0 *actionable* because no patched release supports 3.10 (`transformers 5.25.0` requires `>=3.11`; `lightgbm` CVE-2026-92786 and `pillow` CVE-2026-137940 have no patched release). Use Python 3.11.5+ for patched dependencies. |
| PR #20 dependency review | Completed + verified (review); PR not merged | 14 of 52 target floors require Python >=3.11: 12 unmarked updates would break the 3.10 floor (`accelerate`, `black`, `matplotlib`, `numpy`, `pandas`, `pre-commit`, `scikit-learn`, `scipy`, `shap`, `torch`, `transformers`, `websockets`), while `filelock` and `soupsieve` are marker-gated (`soupsieve` marker corrected to `python_full_version >= "3.11.5"`). The 38 metadata-compatible updates were not merged to avoid unverified major upgrades. Full assessment in `DEPENDENCY_COMPATIBILITY_REPORT.md`. |
| Socket.IO test-client compatibility | Completed + verified locally | Fresh install resolved `Flask-SocketIO 5.7.3` / `python-socketio 5.20.0`, where a rejected handshake returns a disconnected test client instead of raising `ConnectionRefusedError`. Server rejection is unchanged (warning logged, `is_connected() is False`). `tests/unit/test_security_hardening.py` now uses `_assert_socket_connect_rejected()` to accept both behaviors and assert the client is disconnected and `get_received()` raises `not connected`; targeted 13 passed on 3.11.15 and full suites pass on both 3.10.20 and 3.11.15. |
| Docker healthcheck regression | Completed + verified locally | SEC-1 made the old healthcheck URL (`/api/monitoring/components/status`) require auth, causing unhealthy containers. Added minimal unauthenticated `GET /healthz` (no portfolio, signal or config data), changed `Dockerfile` healthcheck to it with timeout=3, updated `DEPLOYMENT.md`, added regression test `test_healthz_is_unauthenticated_and_minimal`. Container runtime itself remains **NOT RUN** locally (Docker unavailable). |
| CI SAST/secret scan jobs | Implemented - not remotely verified | Jobs added to `.github/workflows/ci.yml`; YAML parsed locally. Remote GitHub Actions execution is outstanding. |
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
- Dependency audit: Python 3.11.15 exit 0, 273 resolved, 0 advisories;
  Python 3.10.20 exit 0, 277 resolved, 0 actionable, 96 blocked advisories
  (exact counts above).

---

## 4. Still open / not verified

1. Remote CI `test` (now Python 3.10 + 3.11.9 with TimescaleDB service),
   `security` (3.10 + 3.11.9), `sast` and `docker` jobs have not run yet.
2. Python 3.11.0-3.11.4 cannot install patched `soupsieve>=4.1.4` (it requires
   Python >=3.11.5); BeautifulSoup4 resolves `soupsieve 3.0.1` there, which
   predates the 3.0.2 fixes. Python 3.10 cannot install patched
   pillow/soupsieve/filelock/tornado/transformers floors and still reports 96
   blocked advisories (including no-fix `lightgbm` CVE-2026-92786 and one
   pillow advisory). Use supported Python 3.11.5+ for patched dependencies;
   local 3.11.15 audit resolved 0 advisories.
3. No Docker build/runtime or container healthcheck verification locally
   (`docker` unavailable); CI compose runtime smoke is added but not run.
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
and full test suite pass in clean Python 3.10.20 and 3.11.15 environments;
Python 3.11.15 resolved 0 advisories, while Python 3.10.20 retains 96 blocked
advisories with no installable fix on that interpreter (and 3.11.0-3.11.4
cannot install patched SoupSieve). This is **not** a production security
certification; v1.2.0 should not be released until remote CI (including both
Python floors and the new 3.11.9 test/security matrix), Docker runtime and
TimescaleDB checks complete and maintainer review authorizes release.
