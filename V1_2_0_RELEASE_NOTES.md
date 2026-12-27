# FinSight AI v1.2.0 - Draft Release Notes

**Status:** DRAFT — hardening commits `40df9f2`, `19e7570`, `b20d209` and
docs-only commits `1552a7d`, `4ed2c76` on
`v1.2.0-deps-ci-hardening` (extending the earlier `v1.2.0-engineering` commits
`ec6c4a1`, `7bee834`, `a1d45a7`, `35469a0`, `e1ccfa9`, `d468d1c`, `87a7829`,
plus documentation) are pushed and open as **draft PR #21** against `main`
(head `4ed2c76`).
**Not merged, not tagged, not released, and not ready for release.** Latest
published release remains `v1.1.0`. Remote CI run `52031925650` on `b20d209`
completed **success** across all 11 jobs, including Docker compose smoke;
docs-only head `4ed2c76` also passed run `52153083074` with all 11 jobs green.

**Date:** 2026-12-19

## Highlights

- **Default live signal path (ARCH-1):** 15-agent `CouncilOrchestrator` plus
  mandatory `SignalIntegrityGate`; fails closed to `HOLD`/confidence 0 when the
  council or a trained/calibrated meta-labeler is unavailable. Legacy 6-agent
  path only via explicit `council_v2_enabled=false`.
- **Market data integrity and resilience (DATA-1/2/3, SIG-1):** hard pre-signal
  candle gate (freshness, future timestamps, duplicates, ordering, gaps); stale
  feature-file fallback removed; Binance WebSocket lifecycle wired with REST
  fallback, rolling live CSVs and fail-safe feed health (`DEGRADED` until WS
  event, `STALE` on REST failure).
- **Risk controls (RISK-1/2):** sector, geographic, asset-class and correlation
  exposure limits enforced pre-trade; optional fail-closed circuit breaker;
  mock risk approval fallback removed from `main.py`; opposite-side close clamp
  preserved.
- **ML uncertainty/calibration (ML-1):** Gaussian-NLL training for uncertainty
  heads; chronological out-of-sample guard and metrics; Brier/ECE; chronological
  heterogeneous-ensemble meta/calibration split; timezone normalization fix.
- **Backtest transparency (DOC-2):** CVaR 95/99, buy-and-hold baseline,
  execution-assumption metadata and comparison API; legacy same-bar-close
  results marked non-comparable to default next-bar-open results.
- **Monitoring/dashboard (PERF-1, UI-1/2):** batched metric writes with
  grouped `executemany`; explicit missing-data placeholders; non-finite equity
  filtering; auth-aware dashboard bootstrapping.
- **Security (SEC-1/2/3):** authenticated Socket.IO, per-client HTTP rate
  limiter, Bandit high/high and detect-secrets CI gates, five high Bandit
  findings fixed, minimal unauthenticated `GET /healthz` for container health.
- **Dependencies/CI:** PR #20 52-package audit completed and not merged (14
  bumps require Python >=3.11); Python-version markers keep 3.10 compatible
  and select reviewed pandas 3.1.2 / NumPy 2.4.6 on 3.11+; adopted
  `actions/upload-artifact@v7` from PR #19; CI now includes `typecheck`, `sast`
  and Docker compose runtime `/healthz` smoke.
- **Accounting/docs:** net-realized PnL on the stop-loss/take-profit/max-hold
  close path and documented `pnl_percent`; QA-1 incremental strict mypy gate.

## Verification (updated 2026-12-27)

- Remote CI run `52031925650` on `b20d209` completed **success**
  (2026-12-27T00:31:44Z-00:45:12Z) across all 11 jobs: `lint`, `typecheck`,
  `compile`, `sast` (Bandit high/high clean; detect-secrets scan clean), `security` (3.10 + 3.11.15), `smoke-api` (3.10 + 3.11.15; 33
  passed, 2 skipped each), `test` (3.10 + 3.11.15; 868 passed, 1 skipped each
  with the TimescaleDB service), and `docker` (image build, compose stack
  up/healthy, `/healthz` response, `PostgreSQL backend verified`, and
  `docker compose down -v` teardown).
- Docs-only head `4ed2c76` also completed **success** in run `52153083074`
  (2026-12-27T18:33:07Z-18:43:55Z) across all 11 jobs; intermediate commit
  `1552a7d` failed `sast` on a documentation-line false positive (run
  `52152217662`, cancelled) fixed in `4ed2c76`.
- Local clean venvs Python 3.10.20 and 3.11.15 against temporary plain
  PostgreSQL 12.2: full suite **868 passed, 1 skipped** on both; requirements
  tests **25 passed** on both; targeted security/auth **20 passed**; `pip
  check`, import smoke, compile and Ruff passed.
- Dependency audit: Python 3.11.15 exit 0, 273 resolved, 0 actionable,
  **2 non-actionable no-fix advisories** (`pillow 13.0.0` CVE-2026-137940,
  `lightgbm 4.7.0` CVE-2026-92786) — not 0; Python 3.10.20 exit 0, 277
  resolved, 0 actionable, 96 blocked advisories. Python 3.11.0-3.11.4 fail
  requirements resolution fail-closed on SoupSieve.

**Not verified / open:** real TimescaleDB extension/hypertable/retention
behavior (remote CI used the TimescaleDB image and passed, but does not
explicitly assert extension/hypertable creation); migration scripts
(`migrate_to_timescaledb.py` does not insert source rows yet exits 0;
`migrate_to_postgres.py` skips type-mismatched tables and exits 0) remain
unsafe; built-image `pip-audit`; Dockerfile `HEALTHCHECK` execution; local
Docker runtime; liveness-only `/healthz` with silent SQLite fallback and raw
password URL interpolation; live exchange connectivity;
production-trained/calibrated ML model; PERF-1 timing benchmark.
See `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`,
`DOCKER_TIMESCALEDB_VERIFICATION.md`, `SECURITY_AUDIT.md` and
`UPDATED_REMAINING_ISSUES.md`.

## Important caveats

- **Paper trading only.** No real orders, no real-money execution path.
- **No profitability or accuracy claim.** Untrained/uncalibrated ML
  predictions fail closed and must not be treated as trustworthy.
- **Backtest comparability:** `execution_delay_bars=0` (legacy same-bar close)
  is not directly comparable to default next-bar-open results without stating
  the assumption.
- **No release readiness claim:** v1.2.0 requires maintainer review,
  resolution or explicit acceptance of the remaining blockers (real TimescaleDB
  extension/hypertable validation, migration scripts, residual advisories,
  readiness probe) and explicit authorization before merge/tag/release. Remote
  CI is green on draft PR #21, but the release verdict remains **NOT READY FOR
  RELEASE**.

## Upgrade notes for maintainers

- Default live behavior now uses the 15-agent council + gate and emits `HOLD`
  when no trained/calibrated meta-labeler is available.
- Set `FINAPI_TOKEN` for any non-loopback/networked dashboard exposure; local
  same-origin loopback tokenless mode applies only when unset. Optional rate
  limit env vars: `FINAPI_RATE_LIMIT` (default 600),
  `FINAPI_RATE_WINDOW_SECONDS` (default 60).
- Container healthcheck now probes unauthenticated `/healthz`; do not point
  health checks at authenticated `/api/` routes.
- Python 3.10 keeps pandas 2.x/NumPy <2.4; Python 3.11+ resolves reviewed
  pandas 3.1.2/NumPy 2.4.6 ranges and patched transitive floors.
