# FinSight AI v1.1.0 — Release Notes

**Status:** **released 2026-12-15.**
**Branch:** `v1.1.0-engineering` (merged into `main`)
**Code commits:** `ac224c6`, `054bcd9`; merge commit `2c3616e`
**Pull request:** [#17](https://github.com/axmedbadal/FinSight-AI/pull/17)
**CI:** PR run [`49609732408`](https://github.com/axmedbadal/FinSight-AI/actions/runs/49609732408)
and post-merge `main` run [`49623853743`](https://github.com/axmedbadal/FinSight-AI/actions/runs/49623853743)
— all jobs green (lint, compile, test with TimescaleDB, smoke-api, security
3.10/3.11, docker).
**Release:** [FinSight AI v1.1.0](https://github.com/axmedbadal/FinSight-AI/releases/tag/v1.1.0)
(tag `v1.1.0` → merge commit `2c3616e`).
**Date:** 2026-12-15

---

## Highlights

v1.1.0 is a **correctness and integrity** release for the paper-trading and
research path. It does not add real-money execution, exchange API keys, or a
profitability claim.

### Trading pipeline

- The risk gate now **fails closed** on exceptions and malformed decisions.
  Previously a broken gate could be bypassed.
- `OrderExecutor` performs a second risk check with the **actual order
  notional**, not a placeholder size.
- Closing/reducing a position is no longer blocked by the duplicate-position
  guard, and the in-memory risk book is reconciled from the durable paper
  ledger after every fill.
- Daily loss, weekly loss and drawdown state are updated from realized PnL, so
  those limits can actually trigger.
- Multi-timeframe directions are plumbed from the trading orchestrator through
  the council to the integrity gate.
- Missing or broken meta-label predictions are rejected at the gate instead of
  crashing the council.

### Backtesting

- **Behavior change:** a signal is now filled on the **next bar's open** by
  default (`execution_delay_bars=1`), removing same-bar close look-ahead bias.
- To reproduce legacy same-bar results, explicitly set
  `execution_delay_bars=0`. Old and new results are not directly comparable.
- Costs are charged on both legs and remain hand-checked; drawdown and equity
  math are covered by deterministic tests.

### Data and database resilience

- Duplicate OHLCV timestamps are removed, keeping the latest revision, so
  replayed REST pages or WebSocket reconnects cannot double-count volume.
- WebSocket reconnects back off after clean server closes as well as transport
  errors, preventing a hot loop.
- Paper equity can be read without writing a snapshot; the risk gate and the
  dashboard use the same calculation.
- Interrupted trade/position writes roll back cleanly, retry exactly once, and
  survive a process restart.

### Verification

- **87 new tests**: 12 end-to-end pipeline, 32 risk-gate, 10 orchestrator,
  8 backtest-integrity, 11 data/feed, 7 database-recovery, 4 real-browser,
  3 monitoring-schema.
- Full suite: **763 passed** locally; **759 passed, 1 skipped** in CI against a
  live TimescaleDB service.
- CI-discovered fix: monitoring schema DDL is committed before the SQLite-only
  `PRAGMA` migration, fixing missing tables on PostgreSQL/TimescaleDB.
- Required E2E test: `tests/integration/test_complete_trading_pipeline.py`
  (12 passed).
- Dashboard: all 9 tabs, keyboard navigation and Socket.IO "Live" indicator
  verified in headless Chromium; zero JS/console errors.
- Lint, compile and import smoke: green.
- Dependency audit: **0 actionable**, 93 advisories blocked by Python 3.10
  (patched on 3.11; four `orjson` advisories have no upstream fix).
- Benchmarks: feature engineering −36.8%, backtest −35.8%, council −24.3%,
  risk check −50%; API health endpoint +15.5% (single-host noisy sample).

---

## Upgrade notes

1. **Backtest numbers will change.** This is intentional. Update saved
   comparisons and dashboards to state the execution assumption. Use
   `execution_delay_bars=0` only to reproduce legacy output.
2. **No database migration is required** by this pass. Existing SQLite and
   TimescaleDB schemas remain compatible.
3. **No API route removed.** Trading/monitoring endpoints are unchanged.
4. **No new credential is required.** Paper mode remains the only execution
   mode.
5. Optional `can_open_position(..., side=...)` keyword is additive; legacy
   callers still work.

---

## Compatibility

- Python 3.10.7 is the supported floor used for local verification.
- Python 3.11+ is recommended for patched transitive dependencies.
- Windows 10 was the verification host; CI covers additional environments.
- Test commands exclude the three subprocess/CLI smoke files by default; those
  live in the separate smoke job.

---

## Known issues / open items

These are documented, not release blockers for a paper-only build:

- Socket.IO events are not token-authenticated; the dashboard is intended for
  local/loopback use or behind a trusted proxy.
- No HTTP rate limiting.
- The live signal path still uses the 6-expert inline council rather than the
  15-agent `CouncilOrchestrator`/`SignalIntegrityGate` route exercised by the
  E2E test.
- ML uncertainty heads are untrained; exported standard deviations are not
  calibrated.
- Docker runtime (`compose up`) was not exercised locally; CI builds the image
  on every push to the PR.
- No SAST/secret-scanning CI job; local pattern scans found no committed
  secrets.
- mypy is not CI-gated.
- Backtests do not model order-book depth, queue position or short borrow
  costs.

See `REMAINING_ISSUES.md` and `reports/19_REMAINING_ISSUES.md` for the full list.

---

## Evidence index

- `V1_1_0_ENGINEERING_REPORT.md`
- `TRADING_PIPELINE_VERIFICATION.md`
- `RISK_MANAGEMENT_AUDIT_V1_1.md`
- `BACKTEST_INTEGRITY_REPORT.md`
- `SECURITY_REVIEW_V1_1.md`
- `PERFORMANCE_COMPARISON_V1_1.md`
- `reports/benchmark_baseline_0463a8f.json`
- `reports/benchmark_v1_1_0.json`
- `reports/dependency_audit_v1_1_0.txt`

---

## Publication checklist

- [x] Push `v1.1.0-engineering` and confirm CI on the pushed commit (run `49609732408`, green on `054bcd9`).
- [x] Review PR #17 and obtain explicit maintainer authorization.
- [x] Merge via PR only; `main` is protected (merge commit `2c3616e`).
- [x] Tag `v1.1.0` and publish GitHub release notes.
- [ ] Upload the social preview manually (GitHub has no API for that field).
- [ ] Announce only after the above are complete.

v1.1.0 is **published**. The social preview upload remains a manual GitHub
Settings action; it does not affect the release.
