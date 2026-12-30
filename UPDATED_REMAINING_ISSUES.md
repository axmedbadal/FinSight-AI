# Updated Remaining Issues - v1.2.0 Release Hardening

**Last updated:** 2026-12-30
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`)
**Verification commits:** `3678c21c1469b8f8addb4d90f303501e55417d4e`, `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4`, `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3`, `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79`
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Draft PR:** #21 open, draft, unmerged
**Release verdict:** **NOT READY FOR RELEASE**
**Authoritative reports:** `V1_2_0_FINAL_RELEASE_DECISION.md`, `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `FINAL_VERIFICATION_REPORT.md`, `DOCKER_TIMESCALEDB_VERIFICATION.md`, `SECURITY_REMEDIATION_REPORT.md`, `ML_VALIDATION_REPORT.md`, `MARKET_DATA_RELIABILITY_REPORT.md`, `DATABASE_MIGRATION_VERIFICATION_REPORT.md`

---

## 1. Resolved in this pass

| Area | Resolution | Evidence |
|:--|:--|:--|
| B1 Docker healthcheck | `Dockerfile` and compose healthchecks target `/readyz`; runtime healthy/unhealthy/recovery verified. | CI `docker` job steps for healthcheck, DB outage, and recovery. |
| B2 DB readiness / fail-closed | `/readyz` 200/503 sanitized readiness; `/healthz` remains liveness; explicit backend selection; PostgreSQL outage raises sanitized error without SQLite fallback; paper execution fails closed. | 29 unit tests in `tests/unit/test_database_readiness_and_config.py`; full suite; CI outage/recovery checks. |
| B3 Secure `DATABASE_URL` | Structured `DB_*` env percent-encodes reserved characters and Unicode; malformed URLs rejected/redacted; production docs updated; real connection integration test added. | 29 unit tests; CI migration-integration encoded credential test (1 passed). |
| B4 Unused dependency and Python floors | LightGBM removed after import/runtime checks; version-specific security floors documented; pip-audit 0 actionable on Python 3.10 and 3.11.15. | `requirements.txt`, `tests/test_requirements_parse.py`; CI `security` jobs and pip-audit artifacts. |
| B4/Trivy Python packaging findings | Patched `/opt/venv` packaging tools; removed system packaging tools, ensurepip bundled wheels, and runtime `/opt/venv` `pip` (builder runs `pip check`). Built-image Python findings reduced from 5 HIGH to 0. | `cb5c3ff`, `cca8880`, `8bbe2b0`; CI Trivy artifact (Debian OS 90 unfixed + Python 0) from run `52819847738`. |
| B5 Market-data validation | Kline value/timestamp validation, stale/future/malformed `DEGRADED` handling, mocked REST/WS failure tests, signal-to-`HOLD` gate tests, optional live connectivity probe. | 23 + 14 unit tests (37 passed); optional live probe 3 passed in 12.60 s (connectivity only). |
| B6 ML validation framework | Standalone leak-free split/walk-forward/calibration/regime/cost-aware OOS framework with fail-closed `HOLD` policy and provenance flags; 25 tests. | `ml_validation.py`, `scripts/run_ml_validation.py`, `tests/unit/test_ml_validation_framework.py`, `ML_VALIDATION_REPORT.md`. |
| B7 Container hardening | Digest-pinned Python/TimescaleDB images; multi-stage non-root uid/gid 10001; minimal runtime libraries; no `gcc`; compose capability drop/no-new-privileges/tmpfs; pinned TimescaleDB 2.32.3-pg16. | `Dockerfile`, `docker-compose.yml`, `.dockerignore`, CI `docker` job. |
| CI/secret scan hygiene | Detect-secrets false positives replaced with scanner-safe placeholders; final SAST clean. | CI `sast` job. |

---

## 2. Remaining open issues and risks

| ID | Severity | Issue | Current status / next action | Owner |
|:--|:--|:--|:--|:--|
| R-1 | HIGH | 90 unfixed Debian 12.15 OS HIGH/CRITICAL vulnerabilities in built image (88 HIGH, 2 CRITICAL: `libsqlite3-0` CVE-2025-7458, `zlib1g` CVE-2023-45853); no fixed version available in configured Debian repository at scan time. | Visible in uploaded Trivy artifact; not suppressed. Track Debian/base-image updates, refresh pinned base digest when fixes land, and record documented maintainer risk acceptance or mitigation for this release. | Maintainers / Security |
| R-2 | HIGH | Non-actionable Python advisories: Python 3.11.15 has `pillow 13.0.0` CVE-2026-137940 (no patched release published); Python 3.10 has 96 blocked advisories (94 fixed versions require Python >=3.11; 2 no-fix: `pillow` and `bleach`). | pip-audit reports 0 actionable; advisories tracked. Decide Python 3.10 support policy and monitor/upgrade when upstream releases fixes. Do not suppress. | Maintainers / Security |
| R-3 | HIGH | Production market-data reliability unproven: single live connectivity probe (Binance REST/WS, Yahoo chart) passed, but no soak, latency, rate-limit load, prolonged disconnect, or provider outage validation. | Keep live connectivity test optional; design and run scheduled/soak reliability validation with mocked and real disconnect/rate-limit drills; keep stale/invalid data -> `DEGRADED`/`STALE` and signals -> `HOLD`. | Maintainers / Data |
| R-4 | HIGH | No real-history production ML validation: no curated tracked dataset, no calibrated production model study, no profitability evidence. Synthetic fixture ECE 0.1546 and untracked local CSV SMA OOS mean -5.49% do not support profitability or production ML. | Provide tracked curated historical dataset; run walk-forward/calibration/OOS study with realistic costs/slippage/fills; keep uncalibrated outputs rejected and `HOLD`; make no profitability claim until evidence exists. | Maintainers / ML |
| R-5 | MEDIUM | Docker, Compose, non-root runtime, outage/recovery, Trivy, and TimescaleDB integration verified only in remote GitHub Actions; local environment has no Docker/Podman/TimescaleDB. | Accept remote CI evidence or reproduce locally on a Docker-capable host; keep CI job evidence artifacts. | Maintainers / Release |
| R-6 | LOW | Root filesystem in compose intentionally writable because `/api/settings` atomically rewrites `/app/config.json`; read-only rootfs not enabled. | Documented exception. Future work could move runtime settings to a writable mounted volume if read-only rootfs is required. | Maintainers |
| R-7 | LOW | PR #21 remains draft and unmerged; no v1.2.0 tag/release/deployment. | Maintainer review and explicit authorization required before marking ready, merging, tagging, or releasing. | Maintainers |
| R-8 | INFO | Real-money trading and live order execution remain disabled. | Keep paper-only mode and fail-closed controls; no live order execution tests are authorized. | Maintainers |

---

## 3. Verification status snapshot

- Local full pytest (Python 3.10.7): **1018 passed, 9 skipped, 8 warnings** in 332.76 s.
- Local targeted final suite (new unit tests + requirements/hygiene): **110 passed** in 25.62 s.
- Remote CI final code run `52819847738` on `8bbe2b0`: **12/12 jobs success** (completed `2026-12-30T19:24:00Z`); see `FINAL_VERIFICATION_REPORT.md` for exact job IDs/results; test jobs passed **1018 passed, 6 skipped** on Python 3.10 and 3.11.15; migration-integration passed 53 unit + 1 encoded DB URL + 17 plain PostgreSQL + 5 genuine TimescaleDB tests.
- Final SAST: Bandit clean; detect-secrets **0 findings**.
- Final dependency scan: **0 actionable** Python advisories on both CI environments; container Trivy Python packages **0**; Debian OS 90 unfixed documented.
- `main` unchanged at `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`; feature branch code verified at `8bbe2b0` with final docs commit on top; PR #21 open/draft/unmerged.
