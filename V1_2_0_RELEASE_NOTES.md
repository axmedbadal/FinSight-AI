# FinSight AI v1.2.0 - Draft Release Notes

**Status:** DRAFT - committed locally on `v1.2.0-engineering`, **not pushed,
not reviewed, not merged, not tagged, not released**. Latest published release
remains `v1.1.0`. Code commits: `ec6c4a1`, `7bee834`, `a1d45a7`, `35469a0`,
`e1ccfa9`, `d468d1c`, `87a7829`, plus the documentation commit.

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

## Verification (local, Python 3.10.7)

- Full test suite excluding 3 CLI smoke files: **870 passed, 8 warnings in
  382.43 s (0:06:22)** (baseline on `3858115`: 759 passed, 4 skipped).
- Targeted marker/auth run: **30 passed in 16.90 s**.
- Ruff all checks passed; `py_compile` + `compileall` exit 0; import smoke 20
  modules; incremental mypy success on 3 modules.
- Bandit high/high exit 0 (0 high); broader scan 60 medium / 210 low
  (informational, not gated).
- Secret scan clean (0 findings across 321 tracked/new files with documented
  exclusions).
- Dependency audit: exit 0; 277 resolved dependencies, 0 actionable, 93
  Python-3.10-blocked advisories (filelock 44, pillow 42, soupsieve 3,
  tornado 4).

**Not verified:** remote CI on these commits; local Docker runtime; local
PostgreSQL/TimescaleDB E2E; Python 3.11 install/import/audit; live exchange
connectivity; production-trained/calibrated ML model; PERF-1 timing benchmark.
See `FINAL_VERIFICATION_REPORT.md`, `TEST_VERIFICATION_REPORT.md`,
`V1_2_0_ENGINEERING_AUDIT.md`, `SECURITY_AUDIT.md` and
`UPDATED_REMAINING_ISSUES.md`.

## Important caveats

- **Paper trading only.** No real orders, no real-money execution path.
- **No profitability or accuracy claim.** Untrained/uncalibrated ML
  predictions fail closed and must not be treated as trustworthy.
- **Backtest comparability:** `execution_delay_bars=0` (legacy same-bar close)
  is not directly comparable to default next-bar-open results without stating
  the assumption.
- **No release readiness claim:** v1.2.0 requires maintainer review, green
  remote CI on both Python floors, Docker/TimescaleDB verification and explicit
  authorization before merge/tag/release.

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
