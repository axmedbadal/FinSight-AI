# Updated Remaining Issues - v1.2.0 Release Hardening

**Last updated:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`)
**Verification commits:** `3678c21c1469b8f8addb4d90f303501e55417d4e`, `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4`, `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3`, `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79`, `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` (B4-B6); release documentation is a docs-only commit on top of `09dd56a`
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Draft PR:** #21 open, draft, unmerged
**Latest verified CI:** run `52970322759` on `09dd56a` - 12/12 jobs success
([run URL](https://github.com/axmedbadal/FinSight-AI/actions/runs/52970322759))
**Release verdict:** **NOT READY FOR RELEASE**
**Authoritative reports:** `V1_2_0_FINAL_RELEASE_DECISION.md`, `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `FINAL_VERIFICATION_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`, `ML_VALIDATION_REPORT.md`, `MARKET_DATA_RELIABILITY_REPORT.md` (plus earlier `DOCKER_TIMESCALEDB_VERIFICATION.md` and `DATABASE_MIGRATION_VERIFICATION_REPORT.md` baseline evidence)

---

## 1. Resolved or advanced in this pass

| Area | Resolution / advance | Evidence |
|:--|:--|:--|
| B1 Docker healthcheck | `Dockerfile` and compose healthchecks target `/readyz`; runtime healthy/unhealthy/recovery verified on refreshed image. | CI run `52970322759` `docker` job steps for healthcheck, DB outage, and recovery. |
| B2 DB readiness / fail-closed | `/readyz` 200/503 sanitized readiness; `/healthz` remains liveness; explicit backend selection; PostgreSQL outage raises sanitized error without SQLite fallback; paper execution fails closed. | 29 unit tests in `tests/unit/test_database_readiness_and_config.py`; full suite; CI outage/recovery checks. |
| B3 Secure `DATABASE_URL` | Structured `DB_*` env percent-encodes reserved characters and Unicode; malformed URLs rejected/redacted; production docs updated; real connection integration test added. | 29 unit tests; CI migration-integration encoded credential test (1 passed). |
| B4 Base/CI refresh | Docker base upgraded to digest-pinned `python:3.11.18-slim-trixie@sha256:460ebf...`; CI matrix/reference interpreter updated 3.11.15 -> 3.11.18; dependency floor comments updated for Python 3.11-only fixes. | `Dockerfile`, `.github/workflows/ci.yml`, `requirements.txt`; Trivy/Python package findings remain 0 on new base; pip-audit gates passed. |
| B4 OS advisory reduction | Debian OS findings reduced from 90 (88 HIGH, 2 CRITICAL) on bookworm to 66 HIGH, 0 CRITICAL on trixie; all 66 remain unfixed. | Trivy artifact `18332159055`; `trivy-image-full.txt` summary "Total: 66 (HIGH: 66, CRITICAL: 0)", no fixed version listed. |
| B4 Python support/refresh policy | Proposed policy added to `SECURITY.md` (recommended 3.11.18; 3.10 compatibility-only with blocked advisories tracked; monthly/7-day CVE/base refresh; no automatic risk acceptance). | `SECURITY.md`; **status: proposed for maintainer approval**, not accepted. |
| B5 Market-data contract reliability | Connection liveness now requires valid fresh data before `LIVE`; socket handle cleared on exit for REST fallback; malformed JSON counted toward `malformed_messages`; reconnect backoff resets after healthy session; Yahoo circuit-open check precedes rate-limit token acquisition. Deterministic mocked tests expanded. | `ws_streamer.py`, `data_collector.py`, `tests/unit/test_market_data_contract.py` (28), `tests/unit/test_data_feed_resilience.py` (37), `tests/unit/test_ws_streamer.py` (14); targeted suite 145 passed. |
| B6 Reproducible real-history validation | Tracked 2025 BTCUSDT 1h dataset (8760 rows, 12 verified Binance archive checksums) with manifest/downloader; leak-free chronological/calibrated walk-forward runner; OOS metrics/regimes/uncertainty/cost-aware backtest; fail-closed `HOLD` retained. | `validation_data/BTCUSDT_1h_2025.csv`, `validation_data/BTCUSDT_1h_2025.manifest.json`, `scripts/fetch_validation_history.py`, `ml_validation.py`, `scripts/run_ml_validation.py`, 33 tests; `ML_VALIDATION_REPORT.md`. |
| B7 Container hardening | Digest-pinned Python/TimescaleDB images; multi-stage non-root uid/gid 10001; minimal runtime libraries; no `gcc`; compose capability drop/no-new-privileges/tmpfs; pinned TimescaleDB 2.32.3-pg16. | `Dockerfile`, `docker-compose.yml`, `.dockerignore`, CI `docker` job on new image. |
| CI/secret scan hygiene | Detect-secrets false positives replaced; new manifest uses scanner-safe grouped checksums; final SAST clean. | CI `sast` job; detect-secrets artifact `18330744787` (`results: {}`); targeted local manifest/CSV scan 0 findings. |

---

## 2. Remaining open issues and risks

| ID | Severity | Issue | Current status / next action | Owner |
|:--|:--|:--|:--|:--|
| R-1 | HIGH | 66 unfixed Debian 13.8 OS HIGH vulnerabilities (0 CRITICAL) in built image; no fixed version available in configured repositories at scan time (statuses affected/fix_deferred). | Visible in uploaded Trivy artifact; not suppressed. Track Debian/base-image updates per proposed `SECURITY.md` cadence, refresh pinned base digest when fixes land, and record documented maintainer risk acceptance or mitigation for this release. | Maintainers / Security |
| R-2 | HIGH | Non-actionable Python advisories: Python 3.11.18 has `pillow 13.0.0` CVE-2026-137940 (no patched release published); Python 3.10 has 96 blocked advisories (94 fixed versions require Python >=3.11; 2 no-fix: `pillow` CVE-2026-137940 and `bleach` GHSA-g75f-g53v-794x). | pip-audit reports 0 actionable; advisories tracked. Approve or revise proposed Python support/refresh policy in `SECURITY.md`; decide whether 3.10 remains supported; monitor/upgrade when upstream releases fixes. Do not suppress. | Maintainers / Security |
| R-3 | HIGH | Production market-data reliability unproven. Mocked tests now cover malformed/stale/future data, prolonged disconnect/backoff, reconnect/REST fallback, subscription/liveness consistency, and Yahoo breaker/rate-limit token handling, but no soak, latency, rate-limit load, prolonged live provider outage, multi-region/SLA validation was run. Earlier single optional live connectivity probe (2026-12-29) passed (3 tests, 12.60 s) and was not rerun. | Keep live connectivity test optional; design and run scheduled/soak reliability validation with real disconnect/rate-limit drills; keep stale/invalid data -> `DEGRADED`/`STALE` and signals -> `HOLD`; document monitoring/alerting and provider fallback expectations. | Maintainers / Data |
| R-4 | HIGH | Real-history ML validation now exists but shows no material edge: OOS n=5792, accuracy 0.51899 vs majority baseline 0.50432, Brier 0.24982, Brier skill 0.00066, ECE 0.00423, 99.2% probabilities near threshold; cost-aware OOS SMA backtest mean -37.91% (profitability_claim false). Single symbol/year, simple baseline; no approved production model/version, calibration sign-off, or profitability evidence. | Treat as research evidence only; uncalibrated/unversioned outputs remain `HOLD`; require approved production model, broader multi-asset/multi-year validation, robustness/execution evidence, and maintainer decision before any release claim. Make no profitability claim. | Maintainers / ML |
| R-5 | MEDIUM | Docker, Compose, non-root runtime, outage/recovery, Trivy, and TimescaleDB integration verified only in remote GitHub Actions; local environment has no Docker/Podman/TimescaleDB. | Accept remote CI evidence or reproduce locally on a Docker-capable host; keep CI job evidence artifacts. | Maintainers / Release |
| R-6 | LOW | Root filesystem in compose intentionally writable because `/api/settings` atomically rewrites `/app/config.json`; read-only rootfs not enabled. | Documented exception. Future work could move runtime settings to a writable mounted volume if read-only rootfs is required. | Maintainers |
| R-7 | LOW | PR #21 remains draft and unmerged; no v1.2.0 tag/release/deployment. | Maintainer review and explicit authorization required before marking ready, merging, tagging, or releasing. | Maintainers |
| R-8 | INFO | Real-money trading and live order execution remain disabled. | Keep paper-only mode and fail-closed controls; no live order execution tests are authorized. | Maintainers |

---

## 3. Verification status snapshot

- Local full pytest (Python 3.10.7, CI-equivalent exclusions): **1031 passed, 9 skipped, 8 warnings** in 319.74 s, exit 0.
- Local targeted final suite (B5/B6/requirements/hygiene): **145 passed** in 12.16 s (market-data contract 28, data-feed resilience 37, ws streamer 14, ML validation 33, requirements 24, repository hygiene 9).
- Remote CI `52970322759` on `09dd56a`: **12/12 jobs success** created `2026-12-31T13:08:46Z`, completed `2026-12-31T13:27:18Z`; see `FINAL_VERIFICATION_REPORT.md` for exact job IDs/results. Test jobs: **1031 passed, 6 skipped** on Python 3.10 and Python 3.11.18; smoke-api: **33 passed, 2 skipped** on both; migration-integration: **53 unit + 1 encoded DB URL + 17 plain PostgreSQL + 5 genuine TimescaleDB** tests passed.
- CI SAST: Bandit high/high clean; detect-secrets **0 findings**.
- CI dependency scan: **0 actionable** Python advisories on both 3.10 and 3.11.18; container Trivy Python packages **0**; Debian 13.8 OS **66 HIGH, 0 CRITICAL, unfixed** documented and uploaded.
- Proposed Python support/security-refresh policy in `SECURITY.md` is **not yet approved**; no maintainer risk acceptance is recorded.
- `main` unchanged at `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`; feature branch code verified at `09dd56a` with final docs commit on top; PR #21 open/draft/unmerged.
